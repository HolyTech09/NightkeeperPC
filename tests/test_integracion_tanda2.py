"""Integracion de la segunda tanda UX: «Avisar al instalar» leido desde la ventana sin crear
paginas, el enlace Programas -> Rendimiento y el formato de fecha unico en toda la app.
No toca el sistema: la configuracion va en memoria."""
from __future__ import annotations

import os
import re
from datetime import date, datetime
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

RAIZ = Path(__file__).resolve().parent.parent / "nightkeeper"
AHORA = datetime(2026, 12, 10, 12, 0)


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def config(monkeypatch):
    from nightkeeper.core import rendimiento as ren
    disco = {"cfg": {"perfiles": ren.perfiles_por_defecto(), "activo": "normal", "estado": {},
                     "auto_ram": {"activo": False, "limite": 80}, "vigilar": True, "nunca_cerrar": []}}
    monkeypatch.setattr(ren, "cargar_config", lambda: {**disco["cfg"], "perfiles": list(disco["cfg"]["perfiles"])})
    monkeypatch.setattr(ren, "guardar_config", lambda c: disco.update(cfg={**c, "perfiles": list(c["perfiles"])}))
    return disco


# ---------------------------------------------------------------- formato de fecha
def test_fecha_vive_en_core_y_comunes_la_reexporta():
    from nightkeeper.core import fechas
    from nightkeeper.gui import comunes
    assert comunes.fecha is fechas.fecha and comunes.en_frase is fechas.en_frase
    assert comunes.fecha_corta("2026-12-08 21:48") == comunes.fecha("2026-12-08 21:48")


def test_fecha_y_hora_siempre_lleva_hora():
    from nightkeeper.core.fechas import fecha_y_hora
    assert fecha_y_hora(datetime(2026, 12, 10, 9, 5), AHORA) == "hoy, 9:05"
    assert fecha_y_hora(datetime(2026, 12, 8, 21, 48), AHORA) == "8 dic, 21:48"
    assert fecha_y_hora(datetime(2025, 9, 23, 8, 0), AHORA) == "23 sep 2025, 8:00"
    assert fecha_y_hora(date(2026, 3, 4), AHORA) == "4 mar"          # sin hora: no se inventa
    assert fecha_y_hora("", AHORA) == "—"


def test_en_frase_pone_el_articulo():
    from nightkeeper.core.fechas import en_frase
    assert en_frase("8 dic") == "el 8 dic" and en_frase("8 dic", de=True) == "del 8 dic"
    assert en_frase("hoy, 9:05") == "hoy, 9:05" and en_frase("ayer", de=True) == "de ayer"
    assert en_frase("—") == "—"


def test_textos_de_core_usan_el_formato_nuevo():
    from nightkeeper.core import equipo, informe, restauracion
    assert equipo.texto_bios(equipo.Ficha(bios="AMI 1.2", bios_fecha="2024-03-07")) == "AMI 1.2 (7 mar 2024)"
    t = informe.texto({"inicio": "2025-09-23T03:00:00"})
    assert t.startswith("Mantenimiento automático del 23 sep 2025, 3:00")
    assert restauracion.fecha_local(None) == "—" and restauracion.fecha_exacta(None) == "—"


def test_salud_de_discos_en_herramientas_usa_la_fecha_nueva(app, monkeypatch):
    from nightkeeper.gui import pagina_herramientas as mod
    p = mod.PaginaHerramientas()
    p._poner_salud([], "2025-06-02T10:00:00")
    assert "revisión del 2 jun 2025" in p.cifra_discos.texto.text()
    p.deleteLater()


def test_ya_no_quedan_formatos_de_fecha_armados_a_mano():
    """En lo que se muestra no hay «%d/%m», ni fecha_corta de antes, ni recortes ISO [:10]/[:16]
    de un campo «fecha»/«inicio» (lo guardado en archivos sigue en ISO)."""
    malos = []
    for archivo in list((RAIZ / "gui").glob("*.py")) + list((RAIZ / "core").glob("*.py")):
        for n, linea in enumerate(archivo.read_text(encoding="utf-8").splitlines(), 1):
            if (re.search(r"%d/%m", linea) or re.search(r"(?<![\w.])fecha_corta\(", linea)
                    and archivo.name not in ("comunes.py", "equipo.py", "limpieza.py")
                    or re.search(r"\[['\"](fecha|inicio)['\"]\]\[:1[06]\]", linea)
                    and "strptime" not in linea):
                malos.append(f"{archivo.name}:{n}: {linea.strip()}")
    assert not malos, "\n".join(malos)


# ---------------------------------------------------------------- ventana: «Avisar al instalar»
@pytest.fixture
def ventana(app, config, monkeypatch):
    from nightkeeper.core import rendimiento as ren
    from nightkeeper.core import sistema
    monkeypatch.setattr(sistema, "es_admin", lambda: False)
    monkeypatch.setattr(ren, "memoria", lambda: ren.Memoria(100, 60))
    from nightkeeper.gui import ventana as v
    w = v.VentanaPrincipal()
    yield w
    w.salir_de_verdad = True
    w.bandeja.hide()
    w.deleteLater()


def test_ventana_lee_vigilar_sin_crear_paginas(ventana, config):
    assert ventana._ya_creada("desinstalador") is None and ventana._ya_creada("rendimiento") is None
    assert ventana._vigilar_activo() is True
    config["cfg"]["vigilar"] = False
    assert ventana._vigilar_activo() is False
    assert ventana._ya_creada("desinstalador") is None and ventana._ya_creada("rendimiento") is None


def test_programas_avisa_a_rendimiento_al_cambiar_vigilar(ventana, config):
    ren = ventana.rendimiento
    ren.reloj.stop()
    des = ventana.desinstalador
    assert getattr(ventana, "_vigilar_enlazado", False)
    des.vigilar_cambiado.emit(False)
    assert ren.cfg["vigilar"] is False
    ventana._enlazar_vigilar()                      # una sola conexion aunque se llame otra vez
    des.vigilar_cambiado.emit(True)
    assert ren.cfg["vigilar"] is True

