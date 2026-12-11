"""Iconos de programas, archivos y carpetas (gui/iconos_app.py): parseo de DisplayIcon, respaldo con
inicial, caché en memoria y en disco, pedidos que no bloquean y un icono real de Windows.
Nada de esto toca el sistema: solo lee archivos y el registro."""
from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem, QTreeWidgetItem  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ia(app, tmp_path, monkeypatch):
    from nightkeeper.gui import iconos_app
    monkeypatch.setattr(iconos_app, "CARPETA_CACHE", tmp_path / "cache")
    iconos_app.olvidar_memoria()
    yield iconos_app
    iconos_app.olvidar_memoria()
    _esperar(iconos_app, 3)


def _imagen(color="#FF0000", px=32) -> QImage:
    img = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(color))
    return img


def _esperar(ia, segundos: float) -> None:
    fin = time.time() + segundos
    while ia.pendientes() and time.time() < fin:
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()


# ---------------------------------------------------------------- DisplayIcon
@pytest.mark.parametrize("valor, esperado", [
    ('"C:\\Program Files\\App\\app.exe",0', ("C:\\Program Files\\App\\app.exe", 0)),
    ('"C:\\Program Files\\App\\app.exe", -101', ("C:\\Program Files\\App\\app.exe", -101)),
    ("C:\\Program Files\\App\\app.exe,3", ("C:\\Program Files\\App\\app.exe", 3)),
    ("C:\\Program Files\\App\\app.exe", ("C:\\Program Files\\App\\app.exe", 0)),
    ('"C:\\Ruta, con coma\\app.exe"', ("C:\\Ruta, con coma\\app.exe", 0)),
    ("C:\\Ruta, con coma\\app.exe,2", ("C:\\Ruta, con coma\\app.exe", 2)),
    ("C:\\Datos\\logo.ico", ("C:\\Datos\\logo.ico", 0)),
    ('  "C:\\App\\a.exe"  ', ("C:\\App\\a.exe", 0)),
])
def test_parsear_displayicon(ia, valor, esperado):
    assert ia.parsear_displayicon(valor) == esperado


def test_parsear_displayicon_vacio_y_variables(ia, monkeypatch):
    assert ia.parsear_displayicon("") is None
    assert ia.parsear_displayicon(None) is None
    assert ia.parsear_displayicon('""') is None
    monkeypatch.setenv("NK_PRUEBA", "C:\\Base")
    assert ia.parsear_displayicon("%NK_PRUEBA%\\x.exe,1") == ("C:\\Base\\x.exe", 1)


# ---------------------------------------------------------------- respaldo
def test_respaldo_estable_y_con_inicial(ia):
    assert ia.inicial("  7-Zip") == "7"
    assert ia.inicial("éxito") == "É"
    assert ia.inicial("") == "?"
    assert ia.color_de("Programa de ejemplo") == ia.color_de("programa de ejemplo ")
    colores = {ia.color_de(f"App {i}") for i in range(40)}
    assert len(colores) > 1                      # no todos del mismo color
    ico = ia.respaldo("Editor de Ejemplo", 20)
    assert not ico.isNull()
    assert ia.respaldo("Editor de Ejemplo", 20).cacheKey() == ico.cacheKey()


def test_respaldo_usa_tokens_y_se_recolorea(ia):
    from nightkeeper.gui import efectos, tema
    try:
        tinte, trazo = ia.color_de("Visor Sintetico")
        claves = [k for k in ("MAR", "MENTA", "MIEL", "LILA", "ROSA") if tema.CLARO[k] == (tinte, trazo)]
        assert claves, "el respaldo debe salir de los mosaicos del tema"
        ico = ia.respaldo("Visor Sintetico", 20)
        mapa = tema.usar("oscuro")
        nuevo = efectos.rehacer(ico, mapa)
        assert nuevo is not None and not nuevo.isNull()
        assert ia.color_de("Visor Sintetico") == tema.OSCURO[claves[0]]
    finally:
        tema.usar("claro")


def test_ruta_inexistente_da_respaldo(ia):
    ico = ia.icono_de("C:\\NoExiste\\nada_123.exe,0", "Nada", 20)
    assert ico.cacheKey() == ia.respaldo("Nada", 20).cacheKey()
    assert ia.icono_de(None, "Nada", 20).cacheKey() == ico.cacheKey()
    assert ia.icono_de("app:C:\\NoExiste\\carpeta", "Nada", 20).cacheKey() == ico.cacheKey()


def test_nunca_lanza(ia, monkeypatch):
    def roto(*_):
        raise OSError("falla")
    monkeypatch.setattr(ia, "_extraer", roto)
    assert not ia.icono_de("C:\\Windows\\notepad.exe", "Bloc", 20).isNull()
    ia.pedir(object(), "C:\\Windows\\notepad.exe", "Bloc", 24)     # destino que no sirve
    _esperar(ia, 3)


# ---------------------------------------------------------------- caché
def test_cache_en_memoria(ia, monkeypatch, tmp_path):
    llamadas = []
    exe = tmp_path / "app.exe"
    exe.write_bytes(b"MZ")

    def falso(fuentes, nombre, px):
        llamadas.append(fuentes)
        return _imagen()
    monkeypatch.setattr(ia, "_extraer", falso)
    a = ia.icono_de(str(exe), "App", 20)
    b = ia.icono_de(str(exe), "App", 20)
    assert len(llamadas) == 1
    assert a.cacheKey() == b.cacheKey()
    assert a.cacheKey() != ia.respaldo("App", 20).cacheKey()


def test_cache_en_disco(ia, monkeypatch, tmp_path):
    exe = tmp_path / "herramienta.exe"
    exe.write_bytes(b"MZ")
    monkeypatch.setattr(ia, "_extraer", lambda *_: _imagen("#00AA00"))
    ia.icono_de(str(exe), "Herramienta", 20)
    assert list((tmp_path / "cache").glob("*.png"))
    ia.olvidar_memoria()

    def no_llamar(*_):
        raise AssertionError("debió salir del disco")
    monkeypatch.setattr(ia, "_extraer", no_llamar)
    ico = ia.icono_de(str(exe), "Herramienta", 20)
    assert ico.cacheKey() != ia.respaldo("Herramienta", 20).cacheKey()
    assert ia.limpiar_cache_disco() >= 1


def test_cache_en_disco_recuerda_que_no_hay(ia, monkeypatch, tmp_path):
    exe = tmp_path / "sin_icono.exe"
    exe.write_bytes(b"MZ")
    llamadas = []
    monkeypatch.setattr(ia, "_extraer", lambda *a: llamadas.append(a))
    ia.icono_de(str(exe), "Sin", 20)
    ia.olvidar_memoria()
    ia.icono_de(str(exe), "Sin", 20)
    assert len(llamadas) == 1


# ---------------------------------------------------------------- no bloquea
def test_pedir_no_bloquea(ia, monkeypatch, tmp_path):
    exe = tmp_path / "lento.exe"
    exe.write_bytes(b"MZ")

    def lento(*_):
        time.sleep(0.4)
        return _imagen("#3366FF")
    monkeypatch.setattr(ia, "_extraer", lento)
    tabla = QTableWidget(3, 1)
    items = [QTableWidgetItem(f"Programa {i}") for i in range(3)]
    for i, it in enumerate(items):
        tabla.setItem(i, 0, it)
    recibidos = []
    t0 = time.perf_counter()
    for it in items:
        ia.pedir(it, str(exe), it.text(), 20)
    ia.pedir(recibidos.append, str(exe), "Programa 0", 20)
    rama = QTreeWidgetItem(["Programa 1"])
    ia.pedir((rama, 0), str(exe), "Programa 1", 20)
    assert time.perf_counter() - t0 < 0.1
    assert all(not it.icon().isNull() for it in items)            # el respaldo ya está
    assert recibidos and recibidos[0].cacheKey() == ia.respaldo("Programa 0", 20).cacheKey()
    assert ia.pendientes() == 1                                  # una sola lectura para todos
    _esperar(ia, 5)
    assert ia.pendientes() == 0
    real = ia.icono_de(str(exe), "x", 20).cacheKey()
    assert all(it.icon().cacheKey() == real for it in items)
    assert recibidos[-1].cacheKey() == real
    assert rama.icon(0).cacheKey() == real
    # ya en memoria: llega al momento
    otro = QTableWidgetItem("Programa 4")
    ia.pedir(otro, str(exe), "Programa 4", 20)
    assert otro.icon().cacheKey() == real


def test_pedir_con_fila_borrada(ia, monkeypatch, tmp_path):
    exe = tmp_path / "borrado.exe"
    exe.write_bytes(b"MZ")

    def lento(*_):
        time.sleep(0.2)
        return _imagen()
    monkeypatch.setattr(ia, "_extraer", lento)
    tabla = QTableWidget(1, 1)
    tabla.setItem(0, 0, QTableWidgetItem("x"))
    ia.pedir(tabla.item(0, 0), str(exe), "x", 20)
    tabla.clear()
    tabla.deleteLater()
    _esperar(ia, 3)
    assert ia.pendientes() == 0


def test_icono_app_widget(ia, monkeypatch, tmp_path):
    exe = tmp_path / "widget.exe"
    exe.write_bytes(b"MZ")
    monkeypatch.setattr(ia, "_extraer", lambda *_: _imagen("#AA00AA"))
    w = ia.IconoApp(str(exe), "Widget", 32)
    assert not w.grab().isNull()                  # pinta el respaldo sin fallar
    _esperar(ia, 3)
    assert w._icono is not None
    w.cambiar(None, "Otro")
    assert w._icono is None and not w.grab().isNull()


# ---------------------------------------------------------------- fuentes reales (solo lectura)
@pytest.mark.parametrize("ruta", ["C:\\Windows\\notepad.exe", "C:\\Windows\\explorer.exe"])
def test_icono_real_de_windows(ia, ruta):
    if not os.path.isfile(ruta):
        pytest.skip("no está en esta PC")
    img = ia._extraer((ruta,), "x", 32)
    assert img is not None and img.width() >= 16
    assert any(img.pixelColor(x, y).alpha() > 0 for x in range(0, img.width(), 2)
               for y in range(0, img.height(), 2))
    ico = ia.icono_de(ruta, "Real", 20)
    assert ico.cacheKey() != ia.respaldo("Real", 20).cacheKey()


def test_icono_de_carpeta_y_archivo(ia):
    if not os.path.isdir("C:\\Windows"):
        pytest.skip("no es Windows")
    assert ia._extraer(("C:\\Windows",), "", 32) is not None
    assert ia._extraer(("C:\\Windows\\win.ini",), "", 32) is not None


def test_exe_principal(ia, tmp_path):
    raiz = tmp_path / "Editor Sintetico"
    (raiz / "app-1.2.3").mkdir(parents=True)
    for nombre, peso in (("unins000.exe", 900), ("Update.exe", 800), ("crashpad_handler.exe", 700),
                         ("app-1.2.3/EditorSintetico.exe", 100), ("app-1.2.3/otro.exe", 500)):
        (raiz / nombre).write_bytes(b"MZ" + b"0" * peso)
    assert ia.exe_principal(str(raiz), "Editor Sintetico 1.2").endswith("EditorSintetico.exe")
    assert ia.exe_principal(str(tmp_path / "no"), "x") == ""


def test_logo_tienda(ia, tmp_path):
    (tmp_path / "Assets").mkdir()
    (tmp_path / "AppxManifest.xml").write_text(
        '<Package><Properties><Logo>Assets\\Store.png</Logo></Properties>'
        '<uap:VisualElements Square44x44Logo="Assets\\Lista.png"/></Package>', encoding="utf-8")
    for n in ("Lista.scale-100.png", "Lista.scale-200.png", "Lista.targetsize-48.png",
              "Lista.targetsize-48_altform-unplated.png", "Lista.targetsize-256_altform-unplated.png",
              "Lista.scale-200_contrast-black.png", "Store.png"):
        _imagen().save(str(tmp_path / "Assets" / n))
    assert ia.logo_tienda(str(tmp_path), 40).endswith("Lista.targetsize-48_altform-unplated.png")
    assert ia.logo_tienda(str(tmp_path), 200).endswith("Lista.targetsize-256_altform-unplated.png")
    img = ia._extraer((f"app:{tmp_path}",), "Tienda", 40)
    assert img is not None and img.width() <= 60


# ---------------------------------------------------------------- campos de core
def test_programa_expone_fuentes():
    from nightkeeper.core.desinstalador import Programa, _guid_empacado
    p = Programa("Visor Sintetico", icono='"C:\\X\\visor.exe",0', ubicacion="C:\\X")
    assert p.fuentes_icono == ('"C:\\X\\visor.exe",0', "app:C:\\X")
    assert Programa("Sin nada").fuentes_icono == ()
    assert _guid_empacado("{AC76BA86-7AD7-1033-7B44-AC0F074E4100}") == "68AB67CA7DA73301B744CAF070E41400"
    assert _guid_empacado("NoEsGuid") == ""


def test_asignar_iconos_a_actualizaciones():
    from nightkeeper.core.actualizador import Actualizacion, asignar_iconos
    from nightkeeper.core.desinstalador import Programa
    programas = [Programa("Navegador Sintetico (x64 es-MX)", icono="C:\\N\\nav.exe,0"),
                 Programa("Editor Demo", ubicacion="C:\\E")]
    lista = [Actualizacion("Navegador Sintetico", "Demo.Nav", "1.0", "2.0"),
             Actualizacion("Editor Demo", "Demo.Ed", "1.0", "1.1"),
             Actualizacion("Otra Cosa", "Demo.Otra", "1", "2")]
    asignar_iconos(lista, programas)
    assert [a.icono for a in lista] == ["C:\\N\\nav.exe,0", "app:C:\\E", ""]


def test_elemento_de_inicio_expone_fuente():
    from nightkeeper.core.inicio import Elemento
    e = Elemento("Demo", '"C:\\Demo\\demo.exe" --oculto', "Registro", True, 0, "Run")
    assert e.fuente_icono == "C:\\Demo\\demo.exe"
