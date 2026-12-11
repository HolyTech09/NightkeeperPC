"""Riel con nombre bajo cada icono, grupos, «Mi PC» anclado abajo, atajos e iconos nuevos (informe UX §2)."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_orden_y_grupos():
    from nightkeeper.gui import ventana as v
    assert [c for _, c in v.SECCIONES] == ["panel", "limpieza", "espacio", "desinstalador", "inicio",
                                            "rendimiento", "actualizar", "drivers", "privacidad",
                                            "herramientas", "equipo"]
    assert v.INICIO_DE_GRUPO == {"limpieza", "inicio", "actualizar", "privacidad"}
    assert v.SECCIONES[-1] == v.ABAJO == ("Mi equipo", "equipo")
    assert v.SECCIONES[0][1] == "panel"            # se crea antes del primer pintado (_crear(0))
    assert dict((c, t) for t, c in v.SECCIONES)["desinstalador"] == "Programas"
    assert dict((c, t) for t, c in v.SECCIONES)["inicio"] == "Al iniciar Windows"


def test_nombres_cortos_y_ayudas():
    from nightkeeper.gui import ventana as v
    claves = [c for _, c in v.SECCIONES]
    assert set(v.CORTOS) == set(claves) == set(v.AYUDAS)
    assert v.CORTOS["inicio"] == "Arranque" and v.CORTOS["rendimiento"] == "Velocidad"
    assert v.CORTOS["equipo"] == "Mi PC" and v.CORTOS["limpieza"] == "Limpiar"
    for texto in list(v.CORTOS.values()) + list(v.AYUDAS.values()):
        assert "!" not in texto and "—" not in texto


def test_atajos_en_el_orden_del_riel():
    from nightkeeper.gui import ventana as v
    teclas = [v.tecla_de(i) for i in range(len(v.SECCIONES))]
    assert teclas == ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "E"]
    assert len(set(teclas)) == len(teclas)


def test_ir_a_nombre_acepta_nombres_nuevos_y_viejos():
    from nightkeeper.gui import ventana as v
    i_prog = [c for _, c in v.SECCIONES].index("desinstalador")
    i_ini = [c for _, c in v.SECCIONES].index("inicio")
    for nombre in ("Programas", "desinstalador", "Desinstalador"):
        assert v.indice_de(nombre) == i_prog
    for nombre in ("Al iniciar Windows", "Inicio de Windows", "Arranque", "inicio", "Programas al iniciar"):
        assert v.indice_de(nombre) == i_ini
    assert v.indice_de("Mi PC") == v.indice_de("Mi equipo") == len(v.SECCIONES) - 1
    # los que piden hoy el Panel y Herramientas (ir_a.emit) siguen llegando
    for nombre in ("Espacio en disco", "Rendimiento", "Drivers", "Actualizar programas", "Privacidad",
                   "Herramientas", "Panel"):
        assert v.indice_de(nombre) is not None, nombre
    assert v.indice_de("no existe") is None


def test_orden_de_creacion_intacto():
    from nightkeeper.gui import ventana as v
    assert v.ORDEN_DE_CREACION[0] == "rendimiento"
    assert sorted(v.ORDEN_DE_CREACION) == sorted(c for _, c in v.SECCIONES)


def _riel(app):
    from nightkeeper.gui import ventana as v
    r = v.Riel()
    for n, c in v.SECCIONES:
        b = v.BotonRiel(v.CORTOS[c])
        if (n, c) == v.ABAJO:
            r.anclar_abajo(b)
        else:
            r.agregar(b, c in v.INICIO_DE_GRUPO)
    return r


def test_riel_se_achica_en_ventanas_bajas(app):
    from nightkeeper.gui import ventana as v
    r = _riel(app)
    assert r.ANCHO <= 80 and r.ANCHO_BOTON < r.ANCHO
    assert len(r._en_lista) == 10 and len(r.botones) == 11
    assert r._grupo.count(True) == 4                 # cuatro huecos de grupo
    alta, logo = r.elegir(900)
    assert alta == v.Riel.MEDIDAS[0] and logo
    baja, logo_bajo = r.elegir(v.MINIMO[1] - 2)
    assert baja[0] < alta[0] and not logo_bajo
    # nunca mas grande al bajar la ventana
    anterior = 10_000
    for alto in range(1000, 400, -10):
        m, _ = r.elegir(alto)
        assert m[0] <= anterior
        anterior = m[0]


def test_riel_aplica_la_medida(app):
    r = _riel(app)
    r.resize(r.ANCHO, 600)
    r._acomodar()
    alto = r.medida[0]
    assert all(b.height() == alto and b.width() == r.ANCHO_BOTON for b in r.botones)
    assert r.caja_logo.isHidden() != r.elegir(600)[1]


def test_iconos_nuevos(app):
    from nightkeeper.gui import efectos
    assert efectos.trazo_de_seccion("actualizar") == "descargar"
    assert efectos.trazo_de_seccion("drivers") == "drivers"
    # los botones de recargar siguen pidiendo «actualizar»: flechas en circulo
    assert efectos._TRAZOS["actualizar"] == efectos._TRAZOS["recargar"]
    assert "M12 3v8" not in efectos._TRAZOS["inicio"]             # ya no es el boton de encendido
    assert "M14 15l5 5" not in efectos._TRAZOS["desinstalador"]   # ya no es la cuadricula con X
    for n in ("inicio", "actualizar", "desinstalador"):
        assert not efectos.mosaico(n).isNull()
        assert not efectos.icono_doble(n).isNull()


def test_veredicto(app):
    from nightkeeper.gui.comunes import Veredicto
    v = Veredicto("bien", "350,8 GB libres de 476")
    assert v.nivel == "bien" and not v.isHidden()
    v.poner("atencion", "14,8 de 63,9 GB")
    assert v.nivel == "atencion" and v.texto.text() == "14,8 de 63,9 GB"
    v.poner("", "")
    assert v.isHidden()
    with pytest.raises(ValueError):
        v.poner("verde", "x")
