"""Segunda tanda UX: «Reabrir como administrador» y el formato de fecha único (comunes.fecha).
Nunca se lanza el aviso de UAC de verdad: el relanzador va siempre con monkeypatch."""
from __future__ import annotations

import os
import sys
from datetime import date, datetime, timezone

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nightkeeper.core import sistema  # noqa: E402


@pytest.fixture(autouse=True)
def _sin_uac(monkeypatch):
    def prohibido(*_a, **_k):
        raise AssertionError("se intentó abrir el aviso de UAC de verdad")
    monkeypatch.setattr(sistema, "_shell_runas", prohibido)


# ---------------------------------------------------------------- relanzar
def test_linea_desde_codigo_usa_el_script_y_comillas(monkeypatch, tmp_path):
    monkeypatch.delattr(sys, "frozen", raising=False)
    script = tmp_path / "con espacio" / "app.py"
    exe, params, carpeta = sistema.linea_para_relanzar(["--x", "a b"], str(script))
    assert exe.lower().endswith((".exe", "python", "python3"))
    assert params == f'"{script}" --x "a b"'
    assert carpeta == str(script.parent)


def test_linea_empaquetado_usa_el_mismo_exe(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\NightkeeperPC\NightkeeperPC.exe")
    exe, params, carpeta = sistema.linea_para_relanzar(["--reinstalar-programas", "x"])
    assert exe.endswith("NightkeeperPC.exe") and params == "--reinstalar-programas x"
    assert carpeta == r"C:\Apps\NightkeeperPC"


def test_relanzar_quita_sin_admin_y_devuelve_lo_que_dice_windows(monkeypatch):
    visto = []
    monkeypatch.setattr(sys, "argv", ["app.py", "--sin-admin", "--otra"])
    monkeypatch.setattr(sistema, "_shell_runas", lambda *a: visto.append(a) or False)
    assert sistema.relanzar_como_admin(script="app.py") is False
    assert "--sin-admin" not in visto[0][1] and "--otra" in visto[0][1]


def test_pedir_admin_al_inicio_reutiliza_el_relanzador(monkeypatch):
    import app
    visto = []
    monkeypatch.setattr(sys, "argv", ["app.py"])
    monkeypatch.setattr(sistema, "relanzar_como_admin", lambda args, script: visto.append((args, script)) or True)
    import ctypes
    if not hasattr(ctypes, "windll"):
        pytest.skip("solo Windows")
    monkeypatch.setattr(ctypes.windll.shell32, "IsUserAnAdmin", lambda: 0, raising=False)
    assert app._pedir_admin() is True
    assert visto[0][0] == ["--sin-admin"] and visto[0][1].endswith("app.py")


# ---------------------------------------------------------------- boton en la ventana
@pytest.fixture
def ventana(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(sistema, "es_admin", lambda: False)
    from nightkeeper.gui import ventana as v
    w = v.VentanaPrincipal()
    salidas = []
    monkeypatch.setattr(v.QApplication, "quit", lambda: salidas.append(1))
    monkeypatch.setattr(w, "_confirmar_salida", lambda: True)
    w.salidas = salidas
    yield w
    w.salir_de_verdad = True
    w.bandeja.hide()
    w.deleteLater()


def test_boton_reabrir_esta_junto_al_aviso(ventana):
    b = ventana.barra.b_admin
    assert b is not None and "administrador" in b.text()
    assert "UAC" in b.toolTip()


def test_si_cancela_el_uac_no_pasa_nada(ventana, monkeypatch):
    monkeypatch.setattr(sistema, "relanzar_como_admin", lambda *a, **k: False)
    ventana.barra.b_admin.click()
    assert not ventana.salir_de_verdad and not ventana.salidas


def test_si_acepta_el_uac_se_cierra_esta_copia(ventana, monkeypatch):
    monkeypatch.setattr(sistema, "relanzar_como_admin", lambda *a, **k: True)
    assert ventana.reabrir_como_admin() is True
    assert ventana.salir_de_verdad and ventana.salidas


def test_con_tarea_a_medias_y_espera_no_relanza(ventana, monkeypatch):
    llamado = []
    monkeypatch.setattr(ventana, "_confirmar_salida", lambda: False)
    monkeypatch.setattr(sistema, "relanzar_como_admin", lambda *a, **k: llamado.append(1) or True)
    assert ventana.reabrir_como_admin() is False and not llamado


# ---------------------------------------------------------------- fecha
AHORA = datetime(2026, 12, 10, 18, 0)


@pytest.mark.parametrize("valor, esperado, sin_hora", [
    (datetime(2026, 12, 10, 14, 30), "hoy, 14:30", "hoy"),
    (datetime(2026, 12, 9, 9, 5), "ayer, 9:05", "ayer"),
    (datetime(2026, 12, 1, 9, 5), "1 dic", "1 dic"),
    (datetime(2025, 9, 23, 8, 0), "23 sep 2025", "23 sep 2025"),
    ("2026-12-10T07:03:10", "hoy, 7:03", "hoy"),
    ("2026-12-09 21:48", "ayer, 21:48", "ayer"),
    ("2026-12-10", "hoy", "hoy"),
    (date(2026, 3, 4), "4 mar", "4 mar"),
    ("2027-01-03 10:00", "3 ene 2027", "3 ene 2027"),
])
def test_formato_unico(valor, esperado, sin_hora):
    from nightkeeper.gui.comunes import fecha
    assert fecha(valor, ahora=AHORA) == esperado
    assert fecha(valor, hora=False, ahora=AHORA) == sin_hora


def test_fecha_timestamp_zona_vacio_y_basura():
    from nightkeeper.gui.comunes import fecha
    local = datetime(2026, 12, 10, 11, 15)
    assert fecha(local.timestamp(), ahora=AHORA) == "hoy, 11:15"
    con_zona = local.astimezone(timezone.utc)
    assert fecha(con_zona, ahora=AHORA) == "hoy, 11:15"
    assert fecha(None) == "—" and fecha("") == "—"
    assert fecha("no es fecha") == "no es fecha"
