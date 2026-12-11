"""Captura cada seccion de NightkeeperPC en PNG para revisar el diseño sin abrir la app a mano.

Uso:  python herramientas_dev/capturas.py <carpeta_salida> [seccion ...]
      (tamaño: variable NK_TAM, por defecto 1400x900; el mínimo de la ventana es 1060x560;
       NK_MODO = claro | oscuro | auto, por defecto claro; NK_CAMBIAR = claro|oscuro:
       abre cada sección en NK_MODO, cambia en caliente a ese modo y luego captura, para probar
       el cambio sin reiniciar con los datos ya cargados;
       NK_ESPERA = ms de espera por sección, por defecto 3500: «equipo» necesita unos 6000;
       NK_DEMO=1: datos de ejemplo en lugar de los de esta PC (nightkeeper/demo.py), y antes de
       capturar «panel», «limpieza» y «espacio» pulsa «Analizar» para que salgan con resultados)
      secciones: panel limpieza espacio rendimiento desinstalador actualizar drivers inicio
                 privacidad herramientas equipo
Solo lee: no limpia, no instala y no cambia nada (no pulsa botones).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

salida = Path(sys.argv[1] if len(sys.argv) > 1 else "capturas")
salida.mkdir(parents=True, exist_ok=True)
pedidas = sys.argv[2:]

import os  # noqa: E402

DEMO = os.environ.get("NK_DEMO", "").strip() == "1"
if DEMO:
    from nightkeeper import demo  # noqa: E402
    demo.activar()
app = QApplication(sys.argv[:1])

from nightkeeper.gui import modo  # noqa: E402

modo.iniciar(app, os.environ.get("NK_MODO", "claro"))      # sin leer ni guardar la preferencia
from nightkeeper.gui.ventana import VentanaPrincipal  # noqa: E402

v = VentanaPrincipal()
v._vigia.stop()

ancho, alto = (int(x) for x in os.environ.get("NK_TAM", "1400x900").split("x"))   # NK_TAM=1060x560
v.resize(ancho, alto)
v.show()
claves = [c for _, c, _ in v.paginas]
cola = [claves.index(c) for c in (pedidas or claves) if c in claves]


def siguiente():
    if not cola:
        v.bandeja.hide()
        app.quit()
        return
    i = cola.pop(0)
    v.ir_a(i)
    espera = int(os.environ.get("NK_ESPERA", "3500"))
    if DEMO and claves[i] == "panel":
        QTimer.singleShot(300, v.panel.analizar)
        espera = max(espera, 9000)
    elif DEMO and claves[i] == "limpieza":
        QTimer.singleShot(600, lambda: v._pagina("limpieza").analizar())
        espera = max(espera, 5000)
    elif DEMO and claves[i] == "espacio":
        QTimer.singleShot(600, v.espacio.b_analizar.click)
        espera = max(espera, 5000)
    # tiempo para que la pagina cargue lo que lee al abrirse (listas, medidores)
    QTimer.singleShot(espera, lambda: (v.grab().save(str(salida / f"{claves[i]}.png")), siguiente()))


previa = list(cola) if os.environ.get("NK_CAMBIAR") else []


def empezar():
    # con NK_CAMBIAR primero se abre cada pagina en NK_MODO (asi cargan sus tablas, medidores y
    # avisos con los colores de ese modo) y luego se cambia en caliente: si no, el cambio llega
    # antes que los datos y no prueba nada
    if previa:
        v.ir_a(previa.pop(0))
        QTimer.singleShot(int(os.environ.get("NK_ESPERA", "3500")), empezar)
        return
    if os.environ.get("NK_CAMBIAR"):
        modo.poner(os.environ["NK_CAMBIAR"], guardar=False)
    siguiente()


# espera a que esten todas las paginas para que el cambio las alcance
QTimer.singleShot(int(os.environ.get("NK_ANTES", "1500")), empezar)
app.exec()
print("capturas en", salida)
