"""Integracion de la 1.9.0: secciones nuevas en el menu, colores, iconos y atajos."""
from PySide6.QtGui import QColor

import nightkeeper
from nightkeeper.gui import comunes, efectos, tema
from nightkeeper.gui.pagina_panel import poco_espacio
from nightkeeper.gui.ventana import atajo

GB = 1024 ** 3


def _distancia_tono(a: str, b: str) -> int:
    ha, hb = QColor(a).hue(), QColor(b).hue()
    d = abs(ha - hb) % 360
    return min(d, 360 - d)


def test_version():
    assert nightkeeper.__version__ == "1.9.0"


def test_secciones_nuevas_tienen_color_icono_y_trazo():
    for clave in ("espacio", "equipo"):
        assert clave in tema.SECCIONES
        assert comunes.ICONOS[clave] == clave
        assert clave in efectos._TRAZOS


def test_colores_nuevos_distintos_de_los_demas_y_de_los_estados():
    estados = (tema.VERDE, tema.AMBAR, tema.ROJO)
    for clave in ("espacio", "equipo"):
        c1 = tema.SECCIONES[clave][0]
        for otra, (o1, _, _) in tema.SECCIONES.items():
            if otra != clave and QColor(o1).saturation() > 60:      # el acero es casi gris
                assert _distancia_tono(c1, o1) >= 30, (clave, otra)
        for e in estados:
            assert _distancia_tono(c1, e) >= 30, (clave, e)


def test_colores_unicos():
    principales = [c[0].upper() for c in tema.SECCIONES.values()]
    assert len(principales) == len(set(principales))


def test_atajos():
    assert [atajo(i) for i in range(11)] == ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", ""]


def test_poco_espacio():
    assert poco_espacio(5 * GB, 100 * GB)            # 5 %
    assert not poco_espacio(40 * GB, 100 * GB)
    assert poco_espacio(4 * GB, 30 * GB)             # menos de 5 GB aunque sea > 10 %
    assert not poco_espacio(60 * GB, 500 * GB)       # 12 %
    assert not poco_espacio(0, 0)                    # sin dato
