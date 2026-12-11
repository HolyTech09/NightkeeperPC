"""Modo demo (nightkeeper/demo.py): cambia las fuentes de datos por las de ejemplo. Se prueba en otro
proceso, porque activar() reemplaza funciones del programa y no se deshace."""
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

GUION = r'''
import os, shutil, sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication
app = QApplication([])
from nightkeeper import demo
carpeta = demo.activar()
from nightkeeper.core import (actualizador, drivers, equipo, espacio, historial, informe, inicio,
                              limpieza, privacidad, rendimiento, restauracion, sistema)
from nightkeeper.core import desinstalador as des
from nightkeeper.gui import comunes, iconos_app, pagina_panel

nombres = {a[1] for a in demo.APPS}
assert {p.nombre for p in des.listar_programas()} == nombres
assert all(p.tipo == "tienda" for p in des.listar_apps_tienda())
assert sistema.carpeta_datos() == carpeta and str(carpeta) != ""
assert len(historial.registros()) == 6 and informe.ultima()
assert shutil.disk_usage("C:\\").total == 476 * 1024 ** 3
assert all(e.comando.startswith('"C:\\') for e in inicio.listar())
assert {a.nombre for a in actualizador.buscar()} <= nombres
assert drivers.listar_drivers() and equipo.leer_ficha().modelo == "PC-DEMO"
assert rendimiento.memoria().total == 16 * 1024 ** 3
assert restauracion.leer().puntos and privacidad.estados()
assert pagina_panel.pausa_windows_update() == (None, "")
assert comunes.nombre_de_pila() == "Alex" and pagina_panel.nombre_de_pila() == "Alex"
assert os.environ["USERPROFILE"] == demo.PERFIL

# el árbol de Espacio cuadra: cada carpeta suma lo de sus hijos
r = espacio.analizar("C:\\")
def revisar(n):
    if n.hijos:
        assert n.tamano == sum(h.tamano for h in n.hijos), n.ruta
        assert [h.fila for h in n.hijos] == list(range(len(n.hijos)))
        for h in n.hijos:
            revisar(h)
revisar(r.raiz)

# limpieza: tamaños inventados y rutas de la demo (el Panel las muestra al analizar)
for c in limpieza.todas():
    a = c.analizar()
    assert a.bytes > 0 and not a.archivos, c.clave
    assert all(demo.PERFIL in o or o.startswith("C:\\") for o, _ in c.objetivos), c.objetivos

# iconos: se dibujan, nunca se extraen de un archivo de esta PC
def prohibido(*a, **k):
    raise AssertionError("extrajo un icono real")
iconos_app._una_fuente = prohibido
for fuente in ('"C:\\Program Files\\Aurora\\aurora.exe",0', sys.executable, "C:\\Windows",
               "C:\\Users\\Demo\\Videos\\clip.mp4", "app:C:\\Program Files\\Lienzo Foto"):
    img = iconos_app._extraer(iconos_app._lista_fuentes(fuente), "x", 40)
    assert img is not None and img.width() == 40, fuente

# el aviso de «Respaldos e historial» no enseña la carpeta temporal real (lleva el usuario)
from PySide6.QtWidgets import QMainWindow
from nightkeeper.gui.ventana import BarraTitulo
aviso = BarraTitulo(QMainWindow()).b_datos.toolTip()
assert str(carpeta) not in aviso and demo.PERFIL in aviso, aviso
print("ok")
'''


def test_modo_demo_cambia_todas_las_fuentes():
    entorno = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "NK_DEMO": "1"}
    r = subprocess.run([sys.executable, "-c", GUION, str(RAIZ)], capture_output=True, text=True,
                       timeout=120, env=entorno, cwd=str(RAIZ))
    assert r.returncode == 0, r.stderr[-3000:]
    assert r.stdout.strip().endswith("ok")


def test_sin_nk_demo_no_se_activa():
    from nightkeeper import demo
    assert demo.pedido() is (os.environ.get("NK_DEMO", "").strip() == "1")
    assert demo.ACTIVO is False
