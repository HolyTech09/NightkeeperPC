"""Segunda tanda del informe UX: la hibernacion pasa de Rendimiento a Espacio en disco, «Avisar al
instalar un programa nuevo» pasa a Programas y «Solo buscar restos» deja de ser un boton.

No toca el sistema: la hibernacion, la memoria y la configuracion se simulan."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

GB = 1024 ** 3


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _cfg(vigilar=True):
    from nightkeeper.core import rendimiento as ren
    return {"perfiles": ren.perfiles_por_defecto(), "activo": "normal", "estado": {},
            "auto_ram": {"activo": False, "limite": 80}, "vigilar": vigilar, "nunca_cerrar": []}


@pytest.fixture
def config(monkeypatch):
    """perfiles.json en memoria: lo que se guarda es lo que se vuelve a leer."""
    from nightkeeper.core import rendimiento as ren
    disco = {"cfg": _cfg()}

    def cargar():
        c = disco["cfg"]
        return {**c, "perfiles": list(c["perfiles"])}

    def guardar(c):
        disco["cfg"] = {**c, "perfiles": list(c["perfiles"])}

    monkeypatch.setattr(ren, "cargar_config", cargar)
    monkeypatch.setattr(ren, "guardar_config", guardar)
    return disco


def _h(encendida=True, tipo="completo", tamano=25 * GB, bateria=False):
    from nightkeeper.core import rendimiento as ren
    return ren.Hibernacion(encendida=encendida, tipo=tipo if encendida else "", tamano=tamano if encendida else 0,
                           ruta="C:\\hiberfil.sys", bateria=bateria, inicio_rapido=encendida)


# ---------------------------------------------------------------- rendimiento
def test_rendimiento_ya_no_tiene_hibernacion_ni_la_casilla(app, config, monkeypatch):
    from PySide6.QtWidgets import QCheckBox
    from nightkeeper.core import rendimiento as ren
    from nightkeeper.gui import pagina_rendimiento as mod
    monkeypatch.setattr(ren, "memoria", lambda: ren.Memoria(100, 60))
    monkeypatch.setattr(ren, "hibernacion", lambda: pytest.fail("Rendimiento ya no lee la hibernación"))
    p = mod.PaginaRendimiento()
    p.reloj.stop()
    assert not hasattr(p, "t_hiber") and not hasattr(p, "h_botones")
    textos = [c.text() for c in p.findChildren(QCheckBox)]
    assert "Avisar al instalar un programa nuevo" not in textos
    p.show()
    app.processEvents()
    p.close()
    p.deleteLater()


def test_rendimiento_responde_vigilar_con_lo_guardado_y_no_lo_pisa(app, config, monkeypatch):
    from nightkeeper.core import rendimiento as ren
    from nightkeeper.gui import pagina_rendimiento as mod
    monkeypatch.setattr(ren, "memoria", lambda: ren.Memoria(100, 60))
    p = mod.PaginaRendimiento()
    p.reloj.stop()
    assert p.ch_vigilar.isChecked() is True           # lo que lee ventana.py sigue funcionando
    config["cfg"]["vigilar"] = False                  # se apago desde Programas
    assert p.ch_vigilar.isChecked() is False
    config["cfg"]["vigilar"] = True
    p.limite.setValue(85)                             # guardar desde Rendimiento no lo pisa
    assert config["cfg"]["vigilar"] is True and config["cfg"]["auto_ram"]["limite"] == 85
    p.deleteLater()


# ---------------------------------------------------------------- espacio
@pytest.fixture
def espacio(app, monkeypatch):
    from nightkeeper.core import rendimiento as ren, sistema
    from nightkeeper.gui import pagina_espacio as mod
    monkeypatch.setattr(ren, "memoria", lambda: ren.Memoria(64 * GB, 16 * GB))
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    p = mod.PaginaEspacio()
    yield p, mod
    p.deleteLater()


def test_espacio_muestra_lo_que_ocupa_hiberfil(espacio):
    p, _ = espacio
    p._pintar_hibernacion(_h())
    assert p.h_cifra.text() == "25,0 GB"
    assert "hiberfil.sys" in p.h_estado.text() and "hiberfil.sys" in p.h_cifra.toolTip()
    visibles = [a for a, b in p.h_botones.items() if not b.isHidden()]
    assert visibles == ["reducir", "apagar"]
    assert all(b.toolTip() for b in p.h_botones.values())
    p._pintar_hibernacion(_h(encendida=False))
    assert p.h_cifra.text() == "Desactivada"
    assert [a for a, b in p.h_botones.items() if not b.isHidden()] == ["encender", "reducir"]
    assert p.h_botones["reducir"].text() == "Activar reducida"


def test_espacio_avisa_bateria_sin_hibernar(espacio):
    p, _ = espacio
    p._pintar_hibernacion(_h(tipo="reducido", bateria=True))
    assert not p.h_aviso_caja.isHidden() and "batería" in p.h_aviso.text()
    p._pintar_hibernacion(_h())
    assert p.h_aviso_caja.isHidden()


def test_espacio_pregunta_antes_de_desactivar(espacio, monkeypatch):
    p, mod = espacio
    p._pintar_hibernacion(_h())
    preguntas = []
    monkeypatch.setattr(mod, "preguntar", lambda padre, t, texto, **k: preguntas.append((t, texto, k)) or False)
    monkeypatch.setattr(mod, "en_fondo", lambda *a, **k: pytest.fail("sin confirmar no cambia nada"))
    p.h_botones["apagar"].setEnabled(True)
    p.h_botones["apagar"].click()
    titulo, texto, k = preguntas[0]
    assert titulo == "Desactivar hibernación" and "25,0 GB" in texto and k["peligro"] is True


def test_espacio_sin_admin_no_cambia_la_hibernacion(espacio, monkeypatch):
    from nightkeeper.core import sistema
    p, mod = espacio
    p._pintar_hibernacion(_h())
    monkeypatch.setattr(sistema, "es_admin", lambda: False)
    avisos = []
    monkeypatch.setattr(mod, "informar", lambda *a, **k: avisos.append(a))
    monkeypatch.setattr(mod, "preguntar", lambda *a, **k: pytest.fail("sin admin no pregunta"))
    p._cambiar_hibernacion("apagar")
    assert avisos and "administrador" in avisos[0][2]


def test_espacio_lee_la_hibernacion_al_mostrarse(espacio, monkeypatch):
    p, mod = espacio
    llamadas = []
    monkeypatch.setattr(mod, "en_fondo", lambda f, *a, **k: llamadas.append(f))
    p.show()
    assert len(llamadas) >= 1 and p._hiber_ocupado
    p.close()


def test_espacio_no_preselecciona_archivos(espacio, monkeypatch):
    """Las listas de archivos grandes (y viejos) salen sin nada elegido: nada se manda a la
    Papelera sin que el usuario lo elija, y menos fotos o videos."""
    from nightkeeper.core import espacio as esp
    p, _ = espacio
    monkeypatch.setattr(esp, "protector", lambda: (lambda r: ""))
    archivos = [esp.Archivo("C:\\Videos\\vacaciones.mp4", 3 * GB, 1.0),
                esp.Archivo("C:\\Descargas\\setup.exe", GB, 1.0)]
    p._llenar(p.t_grandes, archivos)
    assert not p.t_grandes.selectedItems()


# ---------------------------------------------------------------- programas
@pytest.fixture
def programas(app, config, monkeypatch):
    from nightkeeper.core import desinstalador as des
    from nightkeeper.gui import pagina_desinstalador as pd
    p = pd.PaginaDesinstalador()
    p.cargado = True
    p.programas = [des.Programa("Juego", "2.0", "Estudio", "2026-09-23", 5 * GB)]
    p._leido = True
    p._llenar()
    yield p, pd
    p.deleteLater()


def test_programas_avisar_guarda_lo_mismo_que_antes(programas, config):
    p, pd = programas
    assert p.a_avisar.isCheckable() and p.a_avisar.isChecked()
    emitidos = []
    p.vigilar_cambiado.connect(emitidos.append)
    p.a_avisar.setChecked(False)
    assert config["cfg"]["vigilar"] is False and emitidos == [False]
    assert p.ch_vigilar.isChecked() is False
    p.a_avisar.setChecked(True)
    assert config["cfg"]["vigilar"] is True and emitidos == [False, True]
    assert p.a_avisar.text() == "Avisar al instalar un programa nuevo" and p.a_avisar.toolTip()


def test_programas_relee_avisar_al_abrir_el_menu(programas, config, monkeypatch):
    p, _ = programas
    config["cfg"]["vigilar"] = False
    monkeypatch.setattr(p.menu_mas, "exec", lambda *a, **k: None)
    p.abrir_mas()
    assert not p.a_avisar.isChecked()


def test_programas_junto_a_desinstalar_no_hay_otro_boton(programas):
    from PySide6.QtWidgets import QPushButton
    p, pd = programas
    assert not hasattr(p, "b_restos")
    textos = [b.text() for b in p.lista_tarjeta.findChildren(QPushButton)]
    assert not any("restos" in t.lower() for t in textos)
    assert pd.RESTOS_SIN_DESINSTALAR in [a.text() for a in p.menu_mas.actions()]


def test_programas_buscar_restos_solo_con_uno_elegido(programas):
    from PySide6.QtCore import QItemSelectionModel
    p, _ = programas
    p.t.clearSelection()
    p._seleccion()
    assert not p.a_restos.isEnabled()
    p.t.selectionModel().select(p.t.model().index(0, 0),
                                QItemSelectionModel.Select | QItemSelectionModel.Rows)
    p._seleccion()
    assert p.a_restos.isEnabled()
