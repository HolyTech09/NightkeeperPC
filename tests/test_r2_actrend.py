"""Ronda 2 (actrend): Actualizar, Rendimiento, Privacidad y Panel, sin tocar el sistema."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


# ---------------------------------------------------------------- rendimiento (core)
def test_restaurar_deshace_el_modo_de_juego(monkeypatch):
    from nightkeeper.core import rendimiento as ren
    puestos = []
    monkeypatch.setattr(ren, "_modo_juego", lambda activar: puestos.append(activar))
    cfg = {"estado": {"modo_juego_antes": False}}
    pasos = []
    ren._restaurar(cfg, pasos)
    assert puestos == [False]
    assert cfg["estado"] == {}
    assert any("juego" in p.lower() for p in pasos)


def test_gamer_guarda_el_modo_de_juego_de_antes(monkeypatch, tmp_path):
    from nightkeeper.core import rendimiento as ren, sistema
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    monkeypatch.setattr(ren, "plan_activo", lambda: "x")
    monkeypatch.setattr(ren, "activar_plan", lambda clave: "x")
    monkeypatch.setattr(ren, "_rutas", lambda exes: {})
    monkeypatch.setattr(ren, "_cerrar_programa", lambda exe: False)
    monkeypatch.setattr(ren, "_servicio_corriendo", lambda s: False)
    monkeypatch.setattr(ren, "_leer_notificaciones", lambda: True)
    monkeypatch.setattr(ren, "_notificaciones", lambda a: None)
    monkeypatch.setattr(ren, "_leer_modo_juego", lambda: False)
    monkeypatch.setattr(ren, "_modo_juego", lambda a: None)
    monkeypatch.setattr(ren, "liberar_ram", lambda: (0, ""))
    cfg = {"perfiles": ren.perfiles_por_defecto(), "estado": {}, "activo": "normal"}
    ren.aplicar_perfil(cfg, "gamer")
    assert cfg["estado"]["modo_juego_antes"] is False


def test_abiertos_solo_lista_los_que_corren_y_no_protegidos(monkeypatch):
    psutil = pytest.importorskip("psutil")
    from nightkeeper.core import rendimiento as ren

    class P:
        def __init__(self, n):
            self.info = {"name": n}

    monkeypatch.setattr(psutil, "process_iter",
                        lambda attrs=None: [P("ms-teams.exe"), P("explorer.exe"), P("OneDrive.exe")])
    cfg = {"perfiles": ren.perfiles_por_defecto(), "nunca_cerrar": ["onedrive.exe"]}
    assert ren.abiertos(cfg, "gamer") == ["ms-teams.exe"]
    assert ren.abiertos(cfg, "normal") == []


# ---------------------------------------------------------------- actualizar
@pytest.fixture
def pagina(app, monkeypatch):
    from nightkeeper.core import actualizador
    monkeypatch.setattr(actualizador, "disponible", lambda: True)
    from nightkeeper.gui import pagina_actualizar
    avisos = []
    monkeypatch.setattr(pagina_actualizar, "informar", lambda *a, **k: avisos.append(a))
    # sin lista guardada ni escritura en Documentos\NightkeeperPC
    monkeypatch.setattr(pagina_actualizar, "leer_ultima", lambda: ("", []))
    monkeypatch.setattr(pagina_actualizar, "guardar_ultima", lambda *a: None)
    p = pagina_actualizar.PaginaActualizar()
    lista = [actualizador.Actualizacion("Uno", "id.1", "1.0", "1.5"),
             actualizador.Actualizacion("Dos", "id.2", "2.3", "3.0"),
             actualizador.Actualizacion("Tres", "id.3", "4.0", "4.1")]
    p._llenar(lista)
    yield p, lista, avisos, pagina_actualizar
    p.deleteLater()
    app.processEvents()


def test_no_llama_a_winget_al_mostrarse(app, monkeypatch):
    from nightkeeper.core import actualizador
    monkeypatch.setattr(actualizador, "disponible", lambda: True)
    monkeypatch.setattr(actualizador, "buscar", lambda: pytest.fail("no debia buscar solo"))
    from nightkeeper.gui import pagina_actualizar
    monkeypatch.setattr(pagina_actualizar, "leer_ultima", lambda: ("", []))   # sin lista guardada
    from nightkeeper.gui.pagina_actualizar import PaginaActualizar
    p = PaginaActualizar()
    p.show()
    app.processEvents()
    assert "Buscar actualizaciones" in p.v_texto.text()
    p.close()
    p.deleteLater()


def test_salto_grande_viene_desmarcado_y_con_aviso_visible(pagina):
    from PySide6.QtCore import Qt
    p, lista, _, _ = pagina
    assert p.t.item(1, 0).checkState() == Qt.Unchecked
    assert "Cambio grande" in p.t.item(1, 4).text()
    assert p.t.item(0, 0).checkState() == Qt.Checked
    assert lista[1] not in p._marcados()


def test_nunca_y_saltar_sin_seleccion_explican_lo_mismo(pagina, monkeypatch):
    p, lista, avisos, mod = pagina
    monkeypatch.setattr(mod, "preguntar", lambda *a, **k: pytest.fail("no debia preguntar"))
    p.conservar()
    p.saltar()
    assert len(avisos) == 2 and "selecciona" in avisos[0][2].lower() and avisos[0][2] == avisos[1][2]
    assert len(p.lista) == 3


def test_saltar_actua_sobre_la_seleccion_y_respeta_marcas(pagina, monkeypatch):
    from PySide6.QtCore import QItemSelectionModel, Qt
    from nightkeeper.core import actualizador
    p, lista, _, mod = pagina
    preguntas = []
    monkeypatch.setattr(mod, "preguntar", lambda padre, t, texto, si="": preguntas.append(texto) or True)
    saltados = []
    monkeypatch.setattr(actualizador, "saltar_version", lambda l: saltados.extend(l))
    p.t.item(2, 0).setCheckState(Qt.Unchecked)            # el usuario desmarca «Tres»
    p.t.selectionModel().select(p.t.model().index(0, 0),
                                QItemSelectionModel.Select | QItemSelectionModel.Rows)
    p.saltar()
    assert saltados == [lista[0]]
    assert "Uno" in preguntas[0]
    assert [a.nombre for a in p.lista] == ["Dos", "Tres"]
    assert p.t.item(1, 0).checkState() == Qt.Unchecked   # «Tres» sigue desmarcado


def test_nunca_actualizar_guarda_y_quita(pagina, monkeypatch):
    from PySide6.QtCore import QItemSelectionModel
    from nightkeeper.core import historial
    p, lista, _, mod = pagina
    monkeypatch.setattr(mod, "preguntar", lambda *a, **k: True)
    guardados = []
    monkeypatch.setattr(historial, "conservar", lambda l: guardados.extend(l))
    for fila in (0, 2):
        p.t.selectionModel().select(p.t.model().index(fila, 0),
                                    QItemSelectionModel.Select | QItemSelectionModel.Rows)
    p.conservar()
    assert [g[0] for g in guardados] == [lista[0].clave, lista[2].clave]
    assert [a.nombre for a in p.lista] == ["Dos"]


# ---------------------------------------------------------------- rendimiento (pagina)
def _cfg_rend(activo="normal"):
    from nightkeeper.core import rendimiento as ren
    return {"perfiles": ren.perfiles_por_defecto(), "activo": activo, "estado": {},
            "auto_ram": {"activo": False, "limite": 80}, "vigilar": False, "nunca_cerrar": []}


def test_rendimiento_no_repite_la_ram_en_la_cabecera(app, monkeypatch):
    from nightkeeper.core import rendimiento as ren
    from nightkeeper.gui import comunes
    from nightkeeper.gui.pagina_rendimiento import PaginaRendimiento
    monkeypatch.setattr(ren, "cargar_config", lambda: _cfg_rend())
    monkeypatch.setattr(ren, "memoria", lambda: ren.Memoria(100, 60))     # 40 %
    claves = []
    original = comunes.Cabecera.dato

    def espia(self, clave, *a, **k):
        claves.append(clave)
        return original(self, clave, *a, **k)

    monkeypatch.setattr(comunes.Cabecera, "dato", espia)
    p = PaginaRendimiento()
    p.reloj.stop()
    p.show()
    app.processEvents()
    p._medir()
    assert "ram" not in claves and "ram" not in p.cabecera.datos
    assert p.barra.subtexto      # el anillo si dice el porcentaje
    p.close()
    p.deleteLater()


def test_editor_de_perfil_abre_plegado_en_el_perfil_activo(app, monkeypatch):
    from nightkeeper.core import rendimiento as ren
    from nightkeeper.gui.pagina_rendimiento import PaginaRendimiento
    cfg = _cfg_rend("gamer")
    monkeypatch.setattr(ren, "cargar_config", lambda: cfg)
    monkeypatch.setattr(ren, "guardar_config", lambda c: None)
    p = PaginaRendimiento()
    p.reloj.stop()
    gamer = next(x for x in cfg["perfiles"] if x.clave == "gamer")
    assert p.combo.currentData() == "gamer"
    assert p.t_editor.text() == f"Ajustes de {gamer.nombre}"
    assert p.editor.isHidden() and p.combo.isHidden()
    assert "Personalizar perfil" in p.b_plegar.text()
    p.b_plegar.click()
    assert not p.editor.isHidden() and not p.combo.isHidden()
    p.b_plegar.click()
    assert p.editor.isHidden()
    # el usuario elige otro perfil para editar: el editor no se mueve si el activo no cambia
    p.combo.setCurrentIndex(p.combo.findData("trabajo"))
    p._marcar_activo()
    assert p.combo.currentData() == "trabajo" and "Trabajo" in p.t_editor.text()
    # cambia el perfil activo: el editor lo sigue
    cfg["activo"] = "gamer"
    p._activo_editor = "trabajo"
    p._marcar_activo()
    assert p.combo.currentData() == "gamer"
    # Normal no tiene ajustes: el editor se queda donde estaba
    cfg["activo"] = "normal"
    p._marcar_activo()
    assert p.combo.currentData() == "gamer"
    p.deleteLater()


def test_gamer_pregunta_antes_de_cerrar_programas_abiertos(app, monkeypatch):
    from nightkeeper.core import rendimiento as ren, sistema
    from nightkeeper.gui import pagina_rendimiento as mod
    monkeypatch.setattr(ren, "cargar_config", lambda: {
        "perfiles": ren.perfiles_por_defecto(), "activo": "normal", "estado": {},
        "auto_ram": {"activo": False, "limite": 80}, "vigilar": False, "nunca_cerrar": []})
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    monkeypatch.setattr(ren, "abiertos", lambda cfg, clave: ["ms-teams.exe"])
    preguntas = []
    monkeypatch.setattr(mod, "preguntar", lambda padre, t, texto, si="": preguntas.append(texto) or False)
    monkeypatch.setattr(mod, "en_fondo", lambda *a, **k: pytest.fail("no debia activar"))
    p = mod.PaginaRendimiento()
    p.reloj.stop()
    p.activar("gamer")
    assert preguntas and "ms-teams.exe" in preguntas[0]
    assert not p.trabajando and p.b_perfiles["normal"].isChecked()
    p.deleteLater()


# ---------------------------------------------------------------- privacidad y panel
def test_privacidad_explica_la_casilla(app, monkeypatch):
    from nightkeeper.core import privacidad
    monkeypatch.setattr(privacidad, "estados", lambda: [])
    from nightkeeper.gui.pagina_privacidad import PaginaPrivacidad
    p = PaginaPrivacidad()
    assert p.t.horizontalHeaderItem(0).text() == "Bloquear"
    assert "Aplicar" in p.t.horizontalHeaderItem(0).toolTip()
    p.deleteLater()


def test_panel_explica_el_primer_uso(app, monkeypatch):
    from nightkeeper.core import programada
    monkeypatch.setattr(programada, "frecuencia", lambda: "")
    from nightkeeper.gui import pagina_panel
    p = pagina_panel.PaginaPanel()
    assert p.estado.text() == pagina_panel.PRIMER_USO
    assert p.b_arreglar.toolTip() == pagina_panel.ANTES
    assert all(f.boton.toolTip() == pagina_panel.ANTES for f in p.fichas)
    p._poner_auto("")
    assert p.f_auto.valor.text() == "Apagado"
    p._poner_auto("semanal")
    assert p.f_auto.valor.text() == "Cada domingo"
    p.deleteLater()
