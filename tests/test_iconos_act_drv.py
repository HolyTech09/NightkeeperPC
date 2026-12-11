"""Iconos en Actualizar (el programa instalado o su inicial) y en Drivers (la clase del dispositivo).
Nada toca el sistema: los programas instalados son de ejemplo y la lectura de iconos va con monkeypatch."""
from __future__ import annotations

import os
from dataclasses import dataclass

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@dataclass
class _Prog:            # lo que importa de desinstalador.Programa
    nombre: str
    fuentes_icono: tuple = ()


_PROGRAMAS = [
    _Prog("Visor Ejemplo 3 (x64 es-MX)", (r"C:\Ejemplo\Visor\visor.exe,0",)),
    _Prog("Notas Demo", ("app:C:\\Ejemplo\\NotasDemo",)),
    _Prog("Sin Icono Demo", ()),
]


# ---------------------------------------------------------------- actualizar
def test_con_iconos_cruza_por_nombre_y_por_id():
    from nightkeeper.core import actualizador
    from nightkeeper.gui.pagina_actualizar import con_iconos
    lista = [actualizador.Actualizacion("Visor Ejemplo 3", "Ejemplo.Visor", "3.0", "3.1"),
             actualizador.Actualizacion("Cuaderno", "Demo.NotasDemo", "1.0", "1.1"),   # solo por Id
             actualizador.Actualizacion("Otro Programa", "Demo.Otro", "1.0", "2.0")]
    con_iconos(lista, _PROGRAMAS)
    assert lista[0].icono == r"C:\Ejemplo\Visor\visor.exe,0"
    assert lista[1].icono == "app:C:\\Ejemplo\\NotasDemo"
    assert lista[2].icono == ""                                   # sin pareja: mosaico con inicial


def test_con_iconos_no_falla_con_datos_raros():
    from nightkeeper.core import actualizador
    from nightkeeper.gui.pagina_actualizar import con_iconos
    lista = [actualizador.Actualizacion("", "", "", "")]
    assert con_iconos(lista, [object()]) is lista


@pytest.fixture
def act(app, monkeypatch):
    from nightkeeper.core import actualizador
    from nightkeeper.gui import iconos_app, pagina_actualizar
    monkeypatch.setattr(actualizador, "disponible", lambda: False)
    monkeypatch.setattr(pagina_actualizar, "informar", lambda *a, **k: None)
    pedidos = []

    def pedir(destino, fuente, nombre="", tam=20):
        pedidos.append((fuente, nombre, tam))
        destino.setIcon(iconos_app.respaldo(nombre, tam))
    monkeypatch.setattr(iconos_app, "pedir", pedir)
    p = pagina_actualizar.PaginaActualizar()
    yield p, pedidos
    p.deleteLater()
    app.processEvents()


def test_actualizar_pide_icono_por_fila_sin_cambiar_alto(act):
    from PySide6.QtCore import QSize
    from nightkeeper.core import actualizador
    from nightkeeper.gui.comunes import ALTO_FILA
    p, pedidos = act
    lista = [actualizador.Actualizacion("Visor Ejemplo", "Ejemplo.Visor", "1.0", "1.1", icono=r"C:\x\v.exe,0"),
             actualizador.Actualizacion("Notas Demo", "Demo.Notas", "1.0", "2.0")]
    p._llenar(lista)
    assert pedidos == [(r"C:\x\v.exe,0", "Visor Ejemplo", 20), ("", "Notas Demo", 20)]
    assert p.t.iconSize() == QSize(20, 20)
    assert not p.t.item(0, 0).icon().isNull() and not p.t.item(1, 0).icon().isNull()
    assert p.t.rowHeight(0) == ALTO_FILA
    # el texto y la casilla siguen igual
    assert p.t.item(0, 0).text() == "Visor Ejemplo"
    assert len(p._marcados()) == 1                       # el salto grande viene sin marcar


def test_actualizar_iconos_tardios_de_lista_guardada(act):
    from nightkeeper.core import actualizador
    p, pedidos = act
    a = actualizador.Actualizacion("Visor Ejemplo", "Ejemplo.Visor", "1.0", "1.1")
    p._llenar([a])
    pedidos.clear()
    a.icono = r"C:\x\v.exe,0"
    p._iconos_listos([a])
    assert pedidos == [(r"C:\x\v.exe,0", "Visor Ejemplo", 20)]
    p._iconos_listos([actualizador.Actualizacion("Otro", "x", "1", "2", icono="y")])   # ya no esta
    assert len(pedidos) == 1


def test_actualizar_buscar_lleva_iconos(act, monkeypatch):
    from nightkeeper.gui import pagina_actualizar
    p, _ = act
    funciones = []
    monkeypatch.setattr(pagina_actualizar, "en_fondo", lambda f, *a, **k: funciones.append(f))
    llamados = []
    monkeypatch.setattr(pagina_actualizar.actualizador, "buscar", lambda: ["lista"])
    monkeypatch.setattr(pagina_actualizar, "con_iconos", lambda l: llamados.append(l) or l)
    p.buscar()
    assert funciones[-1](None) == ["lista"] and llamados == [["lista"]]


# ---------------------------------------------------------------- drivers
@pytest.mark.parametrize("clase, familia", [
    ("DISPLAY", "pantalla"), ("Display", "pantalla"), ("Drivers (Video)", "pantalla"), ("MONITOR", "pantalla"),
    ("MEDIA", "audio"), ("AudioEndpoint", "audio"), ("Drivers (Sound)", "audio"),
    ("NET", "red"), ("Drivers (Networking)", "red"),
    ("USB", "usb"), ("USBDevice", "usb"),
    ("BLUETOOTH", "bluetooth"), ("Bluetooth", "bluetooth"),
    ("DISKDRIVE", "almacenamiento"), ("HDC", "almacenamiento"), ("SCSIAdapter", "almacenamiento"),
    ("Camera", "camara"), ("Image", "camara"),
    ("Keyboard", "teclado"), ("Mouse", "raton"), ("HIDClass", "raton"),
    ("Printer", "impresora"), ("Battery", "bateria"), ("Biometric", "seguridad"),
    ("Extension", "software"), ("SoftwareComponent", "software"),
    ("System", "sistema"), ("Processor", "sistema"), ("", "sistema"), ("Algo Raro", "sistema"),
])
def test_familia_de_clase(clase, familia):
    from nightkeeper.gui.pagina_drivers import familia_de
    assert familia_de(clase) == familia


def test_icono_clase_usa_tokens_y_se_recolorea(app):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QColor
    from nightkeeper.gui import efectos, tema
    from nightkeeper.gui.pagina_drivers import icono_clase
    ico = icono_clase("Display")
    assert QSize(20, 20) in ico.availableSizes()
    assert ico.cacheKey() == icono_clase("MONITOR").cacheKey()      # mismo dibujo: se pinta una vez
    borde = ico.pixmap(QSize(20, 20)).toImage().pixelColor(10, 1)
    assert borde.name().upper() == QColor(tema.MAR[0]).name().upper()
    nuevo = efectos.rehacer(ico, {tema.MAR[0].upper(): "#102030", tema.MAR[1].upper(): "#F0F0F0"})
    assert nuevo is not None
    assert nuevo.pixmap(QSize(20, 20)).toImage().pixelColor(10, 1).name().upper() == "#102030"


@pytest.fixture
def drv(app, monkeypatch):
    from nightkeeper.gui import pagina_drivers as mod
    monkeypatch.setattr(mod, "leer_ultima", lambda: {})
    monkeypatch.setattr(mod, "guardar_ultima", lambda r: None)
    p = mod.PaginaDrivers()
    yield p, mod
    p.deleteLater()
    app.processEvents()


def test_drivers_filas_con_icono_de_clase(drv):
    from PySide6.QtCore import QSize, Qt
    from nightkeeper.gui.comunes import ALTO_FILA
    p, mod = drv
    d = mod.drivers
    p._encontradas([d.Actualizacion(id="1", titulo="Pantalla Ejemplo", clase="Display", dispositivo="Pantalla X"),
                    d.Actualizacion(id="2", titulo="Red Ejemplo", clase="Net", dispositivo="Red X")])
    p.lista = [d.Driver("Audio Demo", clase="MEDIA", proveedor="Demo"),
               d.Driver("Teclado Demo", clase="Keyboard", proveedor="Demo")]
    p._llenar_instalados()
    p._llenar_viejos([d.PaqueteViejo("oem1.inf", "demo.inf", "Demo", "USB", "1.0", "2025-01-01", 10, "2.0")])
    for t in (p.t_act, p.t_inst, p.t_viejos):
        assert t.iconSize() == QSize(20, 20)
        assert t.rowHeight(0) == ALTO_FILA
        assert all(not t.item(i, 0).icon().isNull() for i in range(t.rowCount()))
    assert p.t_act.item(0, 0).icon().cacheKey() == mod.icono_clase("Display").cacheKey()
    assert p.t_act.item(0, 0).checkState() == Qt.Checked
    # el orden de la tabla de instalados sigue funcionando con el icono puesto
    p.t_inst.sortItems(0, Qt.DescendingOrder)
    assert p.t_inst.item(0, 0).text() == "Teclado Demo"
    assert p.t_inst.item(0, 0).icon().cacheKey() == mod.icono_clase("Keyboard").cacheKey()
