"""Captura cada seccion de NightkeeperPC en PNG para revisar el diseño sin abrir la app a mano.

Uso:  python herramientas_dev/capturas.py <carpeta_salida> [seccion ...]
      (tamaño: variable NK_TAM, por defecto 1400x900; el mínimo de la ventana es 1060x560;
       NK_ESPERA = ms de espera por sección, por defecto 3500: «equipo» necesita unos 6000)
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

app = QApplication(sys.argv[:1])
from nightkeeper.gui import tema  # noqa: E402

tema.aplicar(app)
from nightkeeper.gui.ventana import VentanaPrincipal  # noqa: E402

v = VentanaPrincipal()
v._vigia.stop()
import os  # noqa: E402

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
    # tiempo para que la pagina cargue lo que lee al abrirse (listas, medidores)
    QTimer.singleShot(int(os.environ.get("NK_ESPERA", "3500")), lambda: (v.grab().save(str(salida / f"{claves[i]}.png")), siguiente()))


QTimer.singleShot(1500, siguiente)
app.exec()
print("capturas en", salida)
