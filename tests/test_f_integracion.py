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
    assert nightkeeper.__version__ == "2.0.0"


def test_secciones_nuevas_tienen_color_icono_y_trazo():
    for clave in ("espacio", "equipo"):
        assert clave in tema.SECCIONES
        assert comunes.ICONOS[clave] == clave
        assert clave in efectos._TRAZOS


def _luz(color: str) -> float:
    c = QColor(color)
    v = [x / 255 for x in (c.red(), c.green(), c.blue())]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def test_mosaicos_pastel_legibles():
    """Cada seccion tiene su mosaico (tinte claro + icono del mismo tono) y el icono se distingue
    del tinte (3:1, lo que pide WCAG para graficos)."""
    for clave, (tinte, trazo) in tema.SECCIONES.items():
        assert QColor(tinte).lightness() > 215, clave
        a, b = sorted((_luz(tinte), _luz(trazo)))
        assert (b + 0.05) / (a + 0.05) >= 3, clave
        assert _distancia_tono(tinte, trazo) <= 30 or QColor(tinte).saturation() < 40, clave


def test_todas_las_secciones_tienen_mosaico():
    assert set(tema.SECCIONES) == set(comunes.ICONOS)


def test_atajos():
    assert [atajo(i) for i in range(11)] == ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", ""]


def test_poco_espacio():
    assert poco_espacio(5 * GB, 100 * GB)            # 5 %
    assert not poco_espacio(40 * GB, 100 * GB)
    assert poco_espacio(4 * GB, 30 * GB)             # menos de 5 GB aunque sea > 10 %
    assert not poco_espacio(60 * GB, 500 * GB)       # 12 %
    assert not poco_espacio(0, 0)                    # sin dato
