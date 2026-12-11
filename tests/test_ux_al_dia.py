"""Punto 4 y 6 del informe UX: sin cifras gigantes «Sin buscar / Sin analizar» en Espacio, Actualizar y
Drivers; Drivers con subtitulo, Windows Update a la vista, Catalogo en Opciones avanzadas y lo demas en
«Más ▾». Nada toca el sistema: la busqueda, los discos y lo guardado van con monkeypatch."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


# ---------------------------------------------------------------- drivers
@pytest.fixture
def drv(app, monkeypatch):
    from nightkeeper.gui import pagina_drivers as mod
    guardado = []
    monkeypatch.setattr(mod, "leer_ultima", lambda: {})
    monkeypatch.setattr(mod, "guardar_ultima", lambda r: guardado.append(r))
    p = mod.PaginaDrivers()
    yield p, mod, guardado
    p.deleteLater()
    app.processEvents()


def test_drivers_sin_cifra_gigante_antes_de_buscar(drv):
    p, mod, _ = drv
    assert p.cifra.valor.isHidden()
    assert "Sin buscar" not in p.cifra.valor.text() + p.cifra.texto.text() + p.vacio_act.titulo.text()
    assert "Windows Update" in p.cifra.texto.text()
    assert p.cabecera.subtitulo.text().startswith("Si todo funciona, no necesitas tocarlos")


def test_drivers_ultima_busqueda_guardada(app, monkeypatch):
    from nightkeeper.gui import pagina_drivers as mod
    monkeypatch.setattr(mod, "leer_ultima",
                        lambda: {"fecha": "2026-12-08 21:48", "fuente": "wu", "nuevos": 2})
    p = mod.PaginaDrivers()
    assert p.cifra.valor.isHidden()
    assert "Última búsqueda" in p.cifra.texto.text() and "2 drivers nuevos" in p.cifra.texto.text()
    p.deleteLater()


def test_drivers_solo_windows_update_a_la_vista_y_catalogo_en_avanzado(drv, monkeypatch):
    p, mod, guardado = drv
    assert not hasattr(p, "fuente")              # ya no hay selector de fuente
    assert p.avanzado.isHidden()
    assert "Catálogo" in mod.AVISO_CATALOGO and p.aviso_catalogo.text() == mod.AVISO_CATALOGO
    p.b_avanzado.setChecked(True)
    assert not p.avanzado.isHidden()
    llamadas = []
    monkeypatch.setattr(mod, "en_fondo", lambda f, *a, **k: llamadas.append(f))
    p.b_catalogo.click()
    assert llamadas == [mod.drivers.buscar_en_catalogo] and p._buscado_en == "catalogo"
    p._encontradas([])
    assert guardado and guardado[-1]["fuente"] == "catalogo" and guardado[-1]["nuevos"] == 0
    p.b_buscar.click()
    assert llamadas[-1] == mod.drivers.buscar_actualizaciones and p._buscado_en == "wu"


def test_drivers_mas_agrupa_kit_respaldar_y_restaurar(drv):
    p, mod, _ = drv
    textos = [a.text() for a in p.menu_mas.actions()]
    assert mod.KIT == "Drivers de red en USB" and mod.KIT in textos
    assert "Respaldar drivers…" in textos and "Restaurar un respaldo…" in textos
    for viejo in ("b_kit", "b_respaldar", "b_restaurar"):
        assert not hasattr(p, viejo)


def test_texto_ultima():
    from nightkeeper.gui.pagina_drivers import texto_ultima
    assert texto_ultima({}) == ""
    t = texto_ultima({"fecha": "2026-12-08 21:48", "fuente": "catalogo", "nuevos": 1})
    assert "1 driver nuevo" in t and "Catálogo" in t


# ---------------------------------------------------------------- actualizar
def _actualizar(app, monkeypatch, guardada=("", [])):
    from nightkeeper.core import actualizador
    from nightkeeper.gui import pagina_actualizar as mod
    monkeypatch.setattr(actualizador, "disponible", lambda: True)
    monkeypatch.setattr(actualizador, "politicas", lambda: dict(actualizador.POLITICAS))
    monkeypatch.setattr(mod, "leer_ultima", lambda: guardada)
    guardados = []
    monkeypatch.setattr(mod, "guardar_ultima", lambda fecha, lista: guardados.append((fecha, lista)))
    return mod.PaginaActualizar(), guardados, actualizador


def test_actualizar_sin_cifra_gigante_y_con_letra_chica(app, monkeypatch):
    p, guardados, _ = _actualizar(app, monkeypatch)
    assert p.cifra.valor.isHidden()
    assert "Sin buscar" not in p.cifra.texto.text() + p.v_titulo.text()
    assert not p.letra_chica.isHidden() and "condiciones de uso" in p.letra_chica.text()
    assert "condiciones" not in p.v_texto.text()
    assert p.b_reglas.text() == "Excluidos y automático"
    assert guardados == []
    p.deleteLater()


def test_actualizar_muestra_la_ultima_lista_guardada(app, monkeypatch):
    from nightkeeper.core import actualizador
    lista = [actualizador.Actualizacion("Uno", "id.1", "1.0", "1.5")]
    p, guardados, _ = _actualizar(app, monkeypatch, ("2026-12-08 21:48", lista))
    assert p.pila.currentIndex() == 0 and p.t.rowCount() == 1
    assert p.cifra.valor.text() == "1" and not p.cifra.valor.isHidden()
    from nightkeeper.gui.comunes import en_frase, fecha
    assert f"Lista {en_frase(fecha('2026-12-08 21:48'), de=True)}." in p.detalle.text()
    assert p.letra_chica.isHidden()
    p._hecho([(p.lista[0], True, "ok")])          # lo actualizado sale de lo guardado
    assert guardados and guardados[-1] == ("2026-12-08 21:48", [])
    p.deleteLater()


def test_actualizar_guarda_al_buscar(app, monkeypatch):
    p, guardados, actualizador = _actualizar(app, monkeypatch)
    nueva = actualizador.Actualizacion("Dos", "id.2", "2.0", "2.1")
    p._buscado([nueva])
    assert guardados and guardados[-1][1] == [nueva]
    assert p.ultima.startswith("hoy, ")                # «hoy, 21:48»
    assert "Lista" not in p.detalle.text()            # recien buscada: no es «la lista guardada»
    p.deleteLater()


def test_leer_ultima_ignora_campos_desconocidos(monkeypatch):
    from nightkeeper.core import configuracion
    from nightkeeper.gui import pagina_actualizar as mod
    monkeypatch.setattr(configuracion, "preferencias", lambda: {mod.CLAVE_ULTIMA: {
        "fecha": "2026-12-08 21:48",
        "lista": [{"nombre": "Uno", "id": "id.1", "version": "1", "disponible": "2", "otro": 1}]}})
    fecha, lista = mod.leer_ultima()
    assert fecha == "2026-12-08 21:48" and lista[0].nombre == "Uno"


# ---------------------------------------------------------------- espacio
def test_espacio_sin_analizar_ya_no_es_el_titulo_y_dice_usados(app, monkeypatch):
    from nightkeeper.core import espacio
    from nightkeeper.gui import pagina_espacio as mod
    p = mod.PaginaEspacio()
    assert p.inicio.titulo.text() == mod.VACIO_INICIO[0] and "Sin analizar" not in p.inicio.titulo.text()
    raiz = os.environ.get("SystemDrive", "C:") + "\\"
    gb = 1024 ** 3
    p._discos_leidos([espacio.Disco(raiz, "", 100 * gb, 75 * gb, False)])
    assert "usados" in p.leyenda.text() and "25 %" in p.leyenda.text()
    p.deleteLater()


def test_espacio_avisa_de_fotos_y_videos_al_mover(app, monkeypatch, tmp_path):
    from nightkeeper.gui import pagina_espacio as mod
    assert mod.es_foto_o_video(r"C:\x\IMG_0001.JPG") and not mod.es_foto_o_video(r"C:\x\setup.exe")
    p = mod.PaginaEspacio()
    rutas = [str(tmp_path / "vacaciones.mp4"), str(tmp_path / "setup.exe")]
    monkeypatch.setattr(p, "_elegidos", lambda: [(r, 10, None) for r in rutas])
    monkeypatch.setattr(p, "_motivo", lambda r, n: "")
    textos = []
    monkeypatch.setattr(mod, "preguntar", lambda padre, titulo, texto, **k: textos.append(texto) or False)
    p._a_la_papelera()
    assert textos and "1 foto o video" in textos[0]
    p.deleteLater()
