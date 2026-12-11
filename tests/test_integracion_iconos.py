"""Integración de los iconos: el aviso con icono (ficha del programa) y las dos fuentes de icono que
guarda Actualizar programas. Nombres de ejemplo; no toca el sistema."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from nightkeeper.core import actualizador  # noqa: E402

app = QApplication.instance() or QApplication([])


class _Prog:
    def __init__(self, nombre, fuentes):
        self.nombre, self.fuentes_icono = nombre, fuentes


def test_asignar_iconos_guarda_todas_las_fuentes():
    a = actualizador.Actualizacion("Notas Demo", "Demo.NotasDemo", "1.0", "1.1")
    actualizador.asignar_iconos([a], [_Prog("Notas Demo", (r"C:\no\existe.ico", r"app:C:\Demo\Notas"))])
    assert a.icono == r"C:\no\existe.ico|app:C:\Demo\Notas"
    from nightkeeper.gui import iconos_app
    assert iconos_app._lista_fuentes(a.icono) == (r"C:\no\existe.ico", r"app:C:\Demo\Notas")


def test_parecido_corto_no_gana_sin_minimo():
    a = actualizador.Actualizacion("Pintor Ejemplo Pro", "Demo.Pintor", "1.0", "1.1")
    actualizador.asignar_iconos([a], [_Prog("Pin", ("a.exe",)), _Prog("Pintor Ejemplo", ("b.exe",))])
    assert a.icono == "b.exe"


def test_informar_con_icono_lo_pone(monkeypatch):
    from nightkeeper.gui import comunes
    vistos = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: vistos.append(self.iconPixmap().isNull()) or 0)
    pm = QPixmap(40, 40)
    pm.fill()
    comunes.informar(None, "Notas Demo", "Versión 1.0", icono=QIcon(pm))
    comunes.informar(None, "Notas Demo", "Versión 1.0")
    assert vistos[0] is False
