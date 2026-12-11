"""Iconos en la pagina Programas: lista, ficha y dialogo de restos.

No toca el sistema: programas de ejemplo, un extractor de iconos falso y archivos en tmp_path."""
from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

GB = 1024 ** 3


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _imagen(color="#2266AA", px=40) -> QImage:
    img = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(color))
    return img


def _esperar(ia, segundos: float = 3) -> None:
    fin = time.time() + segundos
    while ia.pendientes() and time.time() < fin:
        QApplication.processEvents()
        time.sleep(0.01)
    for _ in range(5):            # el QTimer aplica los lotes que quedaron
        QApplication.processEvents()
        time.sleep(0.02)


@pytest.fixture
def ia(app, tmp_path, monkeypatch):
    from nightkeeper.gui import iconos_app
    monkeypatch.setattr(iconos_app, "CARPETA_CACHE", tmp_path / "cache")
    iconos_app.olvidar_memoria()
    leidos = []

    def falso(fuentes, nombre, px):
        leidos.append(fuentes)
        time.sleep(0.05)
        return None if any("sin_icono" in f for f in fuentes) else _imagen()

    monkeypatch.setattr(iconos_app, "_extraer", falso)
    iconos_app.leidos = leidos
    yield iconos_app
    _esperar(iconos_app)
    iconos_app.olvidar_memoria()


def _programas(tmp_path):
    from nightkeeper.core import desinstalador as des
    exe = tmp_path / "Pintor" / "pintor.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ")
    return [des.Programa("Pintor Ejemplo", "3.1", "Estudio Uno", "2026-05-01", 2 * GB,
                         ubicacion=str(exe.parent), icono=f'"{exe}",0'),
            des.Programa("Notas Demo", "1.0", "Empresa Dos", tamano=300 * 1024 ** 2,
                         ubicacion=str(tmp_path / "sin_icono")),
            des.Programa("Zeta Sin Datos", "0.9", "Nadie")]


@pytest.fixture
def pagina(ia, tmp_path, monkeypatch):
    from nightkeeper.gui import pagina_desinstalador as pd
    avisos = []
    monkeypatch.setattr(pd, "informar", lambda *a, **k: avisos.append((a, k)))
    p = pd.PaginaDesinstalador()
    p.cargado = True                  # que showEvent no lea los programas reales
    p.programas = _programas(tmp_path)
    p._leido = True
    yield p, avisos, pd
    p.deleteLater()
    QApplication.processEvents()


def _fila(p, nombre):
    return next(i for i in range(p.t.rowCount()) if p.t.item(i, 0).data(Qt.UserRole).nombre == nombre)


def test_lista_sale_al_instante_con_respaldo(pagina, ia):
    p, _, pd = pagina
    inicio = time.perf_counter()
    p._llenar()
    assert time.perf_counter() - inicio < 0.5          # el extractor tarda; la lista no lo espera
    assert p.t.iconSize() == QSize(20, 20)
    for i in range(p.t.rowCount()):
        assert not p.t.item(i, 0).icon().isNull()      # mosaico con la inicial desde ya
        assert p.t.rowHeight(i) == p.t.verticalHeader().defaultSectionSize()
    # el que no tiene ni DisplayIcon ni carpeta no se pide al extractor
    _esperar(ia)
    assert all(fuentes for fuentes in ia.leidos)
    assert len(ia.leidos) == 2


def test_llega_el_icono_real(pagina, ia):
    p, _, _ = pagina
    p._llenar()
    fila = _fila(p, "Pintor Ejemplo")
    antes = p.t.item(fila, 0).icon().cacheKey()
    _esperar(ia)
    fila = _fila(p, "Pintor Ejemplo")
    despues = p.t.item(fila, 0).icon()
    assert despues.cacheKey() != antes
    assert despues.pixmap(20, 20).toImage().pixelColor(10, 10).name() == "#2266aa"
    # sin icono propio se queda el mosaico
    sin = p.t.item(_fila(p, "Notas Demo"), 0).icon()
    assert sin.pixmap(20, 20).toImage().pixelColor(10, 10).name() != "#2266aa"


def test_orden_y_filtro_siguen_igual(pagina, ia):
    p, _, _ = pagina
    p._llenar()
    _esperar(ia)
    nombres = [p.t.item(i, 0).data(Qt.UserRole).nombre for i in range(p.t.rowCount())]
    assert nombres[0] == "Pintor Ejemplo"              # lo que mas ocupa primero
    p.buscar.setText("notas")
    visibles = [p.t.item(i, 0).data(Qt.UserRole).nombre for i in range(p.t.rowCount())
                if not p.t.isRowHidden(i)]
    assert visibles == ["Notas Demo"]


def test_volver_a_llenar_antes_de_que_llegue(pagina, ia):
    p, _, _ = pagina
    p._llenar()
    p._llenar()                       # la tabla vieja se borra con iconos en camino
    p.c_apps.setChecked(True)         # y otra vez, ahora vacia
    _esperar(ia)
    assert p.t.rowCount() == 0
    p.c_prog.setChecked(True)
    assert p.t.rowCount() == 3


def test_ficha_pide_icono_grande(pagina, ia):
    p, avisos, pd = pagina
    p.mostrar_detalles(p.programas[0])
    (args, kw), = avisos
    assert args[1] == "Pintor Ejemplo"
    ico = kw.get("icono")
    assert ico is not None and not ico.isNull()
    assert pd.ICONO_FICHA > pd.ICONO


def test_ficha_sin_icono_si_informar_no_lo_acepta(pagina, monkeypatch):
    p, _, pd = pagina
    llamadas = []

    def viejo(padre, titulo, texto, error=False, detalle=""):
        llamadas.append(titulo)
    monkeypatch.setattr(pd, "informar", viejo)
    p.mostrar_detalles(p.programas[1])
    assert llamadas == ["Notas Demo"]


def test_dialogo_restos_con_iconos(app, ia, tmp_path):
    from nightkeeper.core import desinstalador as des
    from nightkeeper.gui import pagina_desinstalador as pd
    carpeta = tmp_path / "DatosPintor"
    carpeta.mkdir()
    restos = [des.Resto("carpeta", str(carpeta), programa="Pintor Ejemplo"),
              des.Resto("registro", r"HKCU\Software\PintorEjemplo", programa="Pintor Ejemplo"),
              des.Resto("registro", r"HKCU\Software\Viejo", programa="Viejo Borrado")]
    (tmp_path / "p").mkdir()
    progs = _programas(tmp_path / "p")
    fuentes = {x.nombre.lower(): x.fuentes_icono for x in progs}
    d = pd.DialogoRestos(None, "Restos", "nota", restos, fuentes=fuentes)
    assert d.t.iconSize() == QSize(20, 20)
    col_que = 2                       # Programa, Tipo, Qué es...
    iconos = {(i, c): not d.t.item(i, c).icon().isNull()
              for i in range(d.t.rowCount()) for c in (0, col_que)}
    filas = {d.restos[i].ruta: i for i in range(len(d.restos))}
    f_carpeta, f_reg = filas[str(carpeta)], filas[r"HKCU\Software\PintorEjemplo"]
    f_viejo = filas[r"HKCU\Software\Viejo"]
    assert iconos[(f_carpeta, col_que)]               # la carpeta lleva icono
    assert not iconos[(f_reg, col_que)]               # el registro no
    # el icono del programa solo en la cabeza de cada grupo
    assert iconos[(f_viejo, 0)]
    cabezas = [i for i in (f_carpeta, f_reg) if iconos[(i, 0)]]
    assert len(cabezas) == 1
    d.reject()                        # al cerrar, lo que siga en camino ya no se pone
    _esperar(ia)
    d.deleteLater()
    QApplication.processEvents()
