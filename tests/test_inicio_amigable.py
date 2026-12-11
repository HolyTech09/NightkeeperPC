"""Al iniciar Windows: nombre amigable, «Recomendado dejar», impacto y aviso con «Deshacer».
Sin tocar el sistema: inicio.cambiar se reemplaza y no se leen archivos."""
from __future__ import annotations

import os

import pytest

from nightkeeper.core import inicio

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _e(nombre, comando=r'"C:\Apps\app.exe"', activo=True, subclave="Run", **kw):
    return inicio.Elemento(nombre, comando, "Registro (tu usuario)", activo, inicio.HKCU, subclave, **kw)


@pytest.mark.parametrize("nombre,comando,amigable,dejar", [
    ("SecurityHealth", r"%windir%\system32\SecurityHealthSystray.exe", "Seguridad de Windows", True),
    ("RtkAudUService", r'"C:\WINDOWS\System32\DriverStore\FileRepository\realtek\RtkAudUService64.exe"',
     "Audio Realtek", True),
    ("electron.app.Bitwarden", r'"C:\Users\Yo\AppData\Local\Programs\Bitwarden\Bitwarden.exe"',
     "Bitwarden", False),
    ("Google Updater Task System 159.0", r'"C:\Program Files\Google\GoogleUpdater\updater.exe"',
     "Actualizador de Google", False),
    ("SynTPEnh", r'"C:\Program Files\Synaptics\SynTP\SynTPEnh.exe"', "Touchpad Synaptics", True),
])
def test_conocidos(nombre, comando, amigable, dejar):
    e = inicio.completar([_e(nombre, comando)], leer_archivos=False)[0]
    assert e.amigable == amigable and e.visible == amigable
    assert bool(e.dejar) == dejar


def test_sin_conocer_queda_su_nombre_y_driverstore_se_recomienda(monkeypatch):
    monkeypatch.setenv("WINDIR", r"C:\Windows")
    a = _e("Cosa Rara", r'"C:\Apps\cosa.exe"')
    b = _e("MiDriver", r'"C:\Windows\System32\DriverStore\FileRepository\x\MiDriver.exe"')
    inicio.completar([a, b], leer_archivos=False)
    assert a.visible == "Cosa Rara" and not a.dejar and not a.tipico
    assert b.dejar == inicio.DRIVER


def test_descripcion_del_archivo_solo_si_el_nombre_es_tecnico(monkeypatch):
    monkeypatch.setattr(inicio, "descripcion_archivo", lambda _r: "Mi Programa Bonito")
    tecnico = _e("com.raro.App", r'"C:\Apps\raro.exe"')
    legible = _e("OnScreen Control", r'"C:\Apps\LMMStartUpApp.exe"')
    inicio.completar([tecnico, legible])
    assert tecnico.visible == "Mi Programa Bonito"
    assert legible.visible == "OnScreen Control"


def test_descripciones_que_no_aclaran():
    assert inicio._descripcion_util("RtkAudUService64", r"C:\x\RtkAudUService64.exe") == ""
    assert inicio._descripcion_util("LMMStartUpApp", r"C:\x\otro.exe") == ""
    assert inicio._descripcion_util("Electron", r"C:\x\a.exe") == ""
    assert inicio._descripcion_util("Proton VPN", r"C:\x\a.exe") == "Proton VPN"
    assert inicio.tecnico("SecurityHealth") and inicio.tecnico("electron.app.Bitwarden")
    assert not inicio.tecnico("Discord") and not inicio.tecnico("OnScreen Control")


def test_descripcion_archivo_no_truena():
    assert inicio.descripcion_archivo("") == ""
    assert inicio.descripcion_archivo(r"C:\no\existe\nada.exe") == ""


def test_impacto_medido_aprox_y_apagado():
    e = inicio.completar([_e("Steam")], leer_archivos=False)[0]
    assert inicio.impacto(e) == ("alto", "aprox")
    assert inicio.impacto(e, {"cpu": [0.02] * 20, "disco": [0.1] * 20}) == ("bajo", "medido")
    assert inicio.impacto(e, {"cpu": [0.02] * 20, "disco": [1.0] * 20}) == ("medio", "medido")
    assert inicio.impacto(e, {"cpu": [0.5] * 20, "disco": [0.0] * 20}) == ("alto", "medido")
    assert inicio.impacto(_e("Desconocido")) == ("", "")
    assert inicio.impacto(_e("Steam", activo=False)) == ("ninguno", "")


# ---------------------------------------------------------------- pagina
@pytest.fixture
def pagina(monkeypatch):
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from nightkeeper.gui import pagina_inicio
    monkeypatch.setattr(pagina_inicio, "informar", lambda *a, **k: None)
    cambios = []

    def cambiar(e, activar):
        cambios.append((e.nombre, activar))
        e.activo = activar
    monkeypatch.setattr(inicio, "cambiar", cambiar)
    p = pagina_inicio.PaginaInicio()
    p.cargado = True          # que showEvent no lea el sistema
    els = inicio.completar([_e("SecurityHealth", r"%windir%\system32\SecurityHealthSystray.exe"),
                            _e("Steam", r'"C:\Steam\steam.exe" -silent'),
                            _e("Viejo", activo=False)], leer_archivos=False)
    p._llenar(els, {"Steam": {"cpu": [0.5] * 20, "disco": [5] * 20}})
    yield p, els, cambios
    p.deleteLater()
    app.processEvents()


def _fila(p, nombre):
    from PySide6.QtCore import Qt
    from nightkeeper.gui.pagina_inicio import C_PROGRAMA
    for f in range(p.t.rowCount()):
        if p.t.item(f, C_PROGRAMA).data(Qt.UserRole).nombre == nombre:
            return f
    raise AssertionError(nombre)


def test_textos_y_columnas(pagina):
    from nightkeeper.gui.pagina_inicio import COLUMNAS
    p, _, _ = pagina
    from PySide6.QtWidgets import QLabel
    assert any(w.text() == "Al iniciar Windows" for w in p.cabecera.findChildren(QLabel))
    assert p.b_actualizar.text() == "Volver a leer"
    assert [p.t.horizontalHeaderItem(i).text() for i in range(p.t.columnCount())] == COLUMNAS
    assert "Comando" not in COLUMNAS and "Estado" not in COLUMNAS


def test_nombre_amigable_ruta_en_tooltip_e_impacto(pagina):
    from nightkeeper.gui.pagina_inicio import C_IMPACTO, C_PROGRAMA, DEJAR, TECNICO
    p, _, _ = pagina
    f = _fila(p, "SecurityHealth")
    it = p.t.item(f, C_PROGRAMA)
    assert it.text() == "Seguridad de Windows" and it.data(TECNICO) == "SecurityHealth"
    assert it.data(DEJAR) and "SecurityHealthSystray.exe" in it.toolTip()
    assert p.t.item(_fila(p, "Steam"), C_IMPACTO).text() == "Alto"
    assert "Medido" in p.t.item(_fila(p, "Steam"), C_IMPACTO).toolTip()
    assert p.t.item(_fila(p, "Viejo"), C_IMPACTO).text() == "Deshabilitado"
    # orden inicial: lo que mas pesa arriba, lo deshabilitado al final
    assert _fila(p, "Steam") == 0 and _fila(p, "Viejo") == p.t.rowCount() - 1


def test_deshabilitar_avisa_y_deshacer_lo_regresa(pagina):
    from PySide6.QtCore import Qt
    from nightkeeper.gui.pagina_inicio import C_PROGRAMA
    p, els, cambios = pagina
    p.t.item(_fila(p, "SecurityHealth"), C_PROGRAMA).setCheckState(Qt.Unchecked)
    assert cambios == [("SecurityHealth", False)]
    assert not p.deshacer.isHidden() and p.deshacer.elemento is els[0]
    assert "Seguridad de Windows" in p.deshacer.texto.text() and "recomienda" in p.deshacer.texto.text()
    p.deshacer.boton.click()
    assert cambios[-1] == ("SecurityHealth", True) and els[0].activo
    assert p.deshacer.isHidden()
    assert p.t.item(_fila(p, "SecurityHealth"), C_PROGRAMA).checkState() == Qt.Checked


def test_volver_a_leer_quita_el_aviso(pagina):
    from PySide6.QtCore import Qt
    from nightkeeper.gui.pagina_inicio import C_PROGRAMA
    p, els, _ = pagina
    p.t.item(_fila(p, "Steam"), C_PROGRAMA).setCheckState(Qt.Unchecked)
    assert not p.deshacer.isHidden()
    p._llenar(els, {})
    assert p.deshacer.isHidden() and p.deshacer.elemento is None


def test_patrones_cortos_no_confunden():
    assert inicio.conocido("SteamService", r"C:\Steam\SteamService.exe")[0] == "Steam"
    assert inicio.conocido("Vegui", r"C:\x\vegui.exe") is None
    assert inicio.conocido("ESET", r"C:\ESET\egui.exe")[0] == "Antivirus ESET"
    assert inicio.conocido("ZoomIt", r"C:\x\ZoomIt.exe") is None
