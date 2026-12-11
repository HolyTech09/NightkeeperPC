"""Restos de actualizaciones de Windows (Windows.old…) y archivo de hibernacion.
Solo carpetas temporales; powercfg y el registro se reemplazan (nunca se corren de verdad)."""
import os
import time

import _winapi
import pytest

from nightkeeper.core import limpieza, rendimiento


# ---------------------------------------------------------------- arbol de prueba
def _arbol(tmp_path):
    """victima/ con subcarpetas, un archivo de solo lectura, un enlace duro y un junction que
    apunta a afuera/ (como Windows.old\\Users\\x\\Datos de programa -> C:\\ProgramData)."""
    victima, afuera = tmp_path / "victima", tmp_path / "afuera"
    (victima / "a" / "b").mkdir(parents=True)
    (afuera / "sub").mkdir(parents=True)
    (afuera / "sub" / "importante.txt").write_bytes(b"no me borres")
    (victima / "a" / "b" / "f.bin").write_bytes(b"x" * 1000)
    ro = victima / "ro.txt"
    ro.write_bytes(b"y" * 10)
    os.chmod(ro, 0o444)
    os.link(victima / "a" / "b" / "f.bin", victima / "duro.bin")
    _winapi.CreateJunction(str(afuera), str(victima / "a" / "enlace"))
    return victima, afuera


def test_borrar_arbol_no_sigue_enlaces_y_borra_todo(tmp_path):
    victima, afuera = _arbol(tmp_path)
    r = limpieza.borrar_arbol(str(victima), [str(victima)])
    assert not victima.exists()
    assert r.raiz_borrada and r.fallidos == 0
    assert (afuera / "sub" / "importante.txt").read_bytes() == b"no me borres"
    assert r.liberado == 1010          # el enlace duro se cuenta una vez


def test_medir_arbol_no_sigue_enlaces_ni_cuenta_doble(tmp_path):
    victima, afuera = _arbol(tmp_path)
    (afuera / "grande.bin").write_bytes(b"z" * 50_000)
    tam, n = limpieza.medir_arbol(str(victima))
    assert (tam, n) == (1010, 3)


def test_borrar_arbol_rechaza_lo_que_no_esta_permitido(tmp_path):
    victima, afuera = _arbol(tmp_path)
    with pytest.raises(ValueError):
        limpieza.borrar_arbol(str(afuera), [str(victima)])
    with pytest.raises(ValueError):       # una subcarpeta de la permitida tampoco
        limpieza.borrar_arbol(str(victima / "a"), [str(victima)])
    with pytest.raises(ValueError):       # ni la carpeta de arriba
        limpieza.borrar_arbol(str(tmp_path), [str(victima)])
    assert (afuera / "sub" / "importante.txt").exists() and (victima / "a" / "b").exists()


def test_comprobar_raiz_rechaza_enlaces_raiz_del_disco_y_windows(tmp_path):
    victima, afuera = _arbol(tmp_path)
    enlace = victima / "a" / "enlace"
    with pytest.raises(ValueError):                       # la raiz misma es un junction
        limpieza.comprobar_raiz(str(enlace), [str(enlace)])
    with pytest.raises(ValueError):                       # el camino pasa por un junction
        limpieza.comprobar_raiz(str(enlace / "sub"), [str(enlace / "sub")])
    with pytest.raises(ValueError):
        limpieza.comprobar_raiz("C:\\", ["C:\\"])
    with pytest.raises(ValueError):
        limpieza.comprobar_raiz(limpieza.WINDIR, [limpieza.WINDIR])
    with pytest.raises(ValueError):                       # no existe
        limpieza.comprobar_raiz(str(tmp_path / "nada"), [str(tmp_path / "nada")])
    # exacta, sin importar mayusculas
    assert limpieza.comprobar_raiz(str(victima).upper(), [str(victima)])


def test_rutas_restos_son_fijas_en_la_raiz_del_disco(monkeypatch):
    monkeypatch.setenv("SystemDrive", "D:")
    assert limpieza.rutas_restos() == {
        "windows_old": r"D:\Windows.old", "windows_bt": r"D:\$WINDOWS.~BT",
        "windows_ws": r"D:\$Windows.~WS", "windows_q": r"D:\$WINDOWS.~Q", "windows_esd": r"D:\ESD"}
    monkeypatch.setenv("SystemDrive", r"C:\Users\x")       # valor raro: se usa C:
    assert limpieza.rutas_restos()["windows_old"] == r"C:\Windows.old"


def test_categorias_restos_nunca_marcadas_ni_automaticas(monkeypatch):
    monkeypatch.setenv("WINDOWS", "NO-EXPANDIR")      # «$WINDOWS» no debe tomarse como variable
    for c in limpieza.categorias_restos():
        assert not c.marcada and c.requiere_admin and c.advertencia and not c.recordar_marca
        assert c.grupo == limpieza.GRUPO_RESTOS
        patron, modo = c.objetivos[0]
        assert os.path.expandvars(patron) == c.ruta and modo == "contenido"
    # mismo filtro que programada.py y pagina_panel.py: lo que lleva advertencia no entra
    elegidas = [c for c in limpieza.categorias_restos() if not getattr(c, "advertencia", "")]
    assert elegidas == []
    old = next(c for c in limpieza.categorias_restos() if c.clave == "windows_old")
    assert "volver a la versión anterior" in old.advertencia


def test_resto_usa_su_ruta_y_pide_admin(tmp_path, monkeypatch):
    carpeta = tmp_path / "Windows.old"
    (carpeta / "Windows").mkdir(parents=True)
    (carpeta / "Windows" / "x.dll").write_bytes(b"1" * 300)
    monkeypatch.setattr(limpieza, "rutas_restos", lambda: {"windows_old": str(carpeta)})
    c = limpieza.RestoDeActualizacion(*limpieza._RESTOS[0])
    assert c.existe()
    a = c.analizar()
    assert (a.bytes, a.elementos) == (300, 1) and a.aviso.startswith(("Del ", "De hoy", "De ayer"))
    monkeypatch.setattr(c, "abiertos", lambda: [])
    monkeypatch.setattr(limpieza.sistema, "es_admin", lambda: False)
    assert "administrador" in c.limpiar(a).aviso and carpeta.exists()
    monkeypatch.setattr(limpieza.sistema, "es_admin", lambda: True)
    r = c.limpiar(a)
    assert r.liberado == 300 and not carpeta.exists() and not c.existe()


def test_resto_no_borra_si_el_instalador_de_windows_trabaja(tmp_path, monkeypatch):
    carpeta = tmp_path / "bt"
    carpeta.mkdir()
    monkeypatch.setattr(limpieza, "rutas_restos", lambda: {"windows_bt": str(carpeta)})
    c = limpieza.RestoDeActualizacion(*limpieza._RESTOS[1])
    monkeypatch.setattr(c, "abiertos", lambda: ["SetupHost"])
    monkeypatch.setattr(limpieza.sistema, "es_admin", lambda: True)
    assert "instalador" in c.limpiar(limpieza.Analisis()).aviso and carpeta.exists()


def test_aviso_antiguedad():
    ahora = time.mktime((2026, 12, 4, 12, 0, 0, 0, 0, -1))
    assert limpieza.aviso_antiguedad("windows_old", ahora - 3 * 86400, ahora).endswith(
        "aún puedes volver a la versión anterior (quedan 7 días)")
    assert limpieza.aviso_antiguedad("windows_old", ahora - 9.5 * 86400, ahora).endswith(
        "(queda 1 día)")
    assert "ya pasaron" in limpieza.aviso_antiguedad("windows_old", ahora - 30 * 86400, ahora)
    assert limpieza.aviso_antiguedad("windows_bt", ahora - 30 * 86400, ahora) == "Del 4 nov"
    assert limpieza.aviso_antiguedad("windows_bt", ahora - 400 * 86400, ahora) == "Del 30 oct 2025"
    assert limpieza.aviso_antiguedad("windows_bt", ahora - 86400, ahora) == "De ayer"
    assert limpieza.aviso_antiguedad("windows_old", 0, ahora) == ""


# ---------------------------------------------------------------- hibernacion
GB = 1024 ** 3


def test_interpretar_hibernacion():
    f = rendimiento.interpretar_hibernacion
    assert f(0, 2, 0, 16 * GB, 1) == (False, "", False)
    assert f(1, 2, 6 * GB, 16 * GB, 1) == (True, "completo", True)
    assert f(1, 1, 3 * GB, 16 * GB, 0) == (True, "reducido", False)
    assert f(1, None, 3 * GB, 16 * GB, None) == (True, "reducido", True)    # sin tipo: por tamaño
    assert f(1, None, 6 * GB, 16 * GB, None) == (True, "completo", True)
    assert f(None, None, 0, 16 * GB, 1) == (False, "", False)               # sin registro ni archivo


def _h(encendida, tipo="completo", tamano=6 * GB, bateria=False):
    return rendimiento.Hibernacion(encendida, tipo if encendida else "", tamano, r"C:\hiberfil.sys",
                                   encendida, bateria)


def test_acciones_hibernacion_segun_estado():
    assert rendimiento.acciones_hibernacion(_h(True)) == ["reducir", "apagar"]
    assert rendimiento.acciones_hibernacion(_h(True, "reducido")) == ["completo", "apagar"]
    assert rendimiento.acciones_hibernacion(_h(False)) == ["encender", "reducir"]
    assert _h(False).texto == "Desactivada" and _h(True, "reducido").texto == "Reducida"


def test_cambiar_hibernacion_corre_los_comandos_exactos(monkeypatch):
    corridos = []
    monkeypatch.setattr(rendimiento.sistema, "ejecutar",
                        lambda cmd, tiempo=None: (corridos.append(cmd), (0, ""))[1])
    monkeypatch.setattr(rendimiento, "hibernacion", lambda: _h(True, "reducido"))
    assert rendimiento.cambiar_hibernacion("reducir").tipo == "reducido"
    assert corridos == [["powercfg", "/hibernate", "on"],
                        ["powercfg", "/hibernate", "/type", "reduced"]]
    corridos.clear()
    rendimiento.cambiar_hibernacion("apagar")
    assert corridos == [["powercfg", "/hibernate", "off"]]
    corridos.clear()
    rendimiento.cambiar_hibernacion("encender")
    assert corridos == [["powercfg", "/hibernate", "on"]]
    corridos.clear()
    rendimiento.cambiar_hibernacion("completo")
    assert corridos[-1] == ["powercfg", "/hibernate", "/type", "full"]
    with pytest.raises(ValueError):
        rendimiento.cambiar_hibernacion("borrar")


def test_cambiar_hibernacion_falla_con_el_mensaje_de_windows(monkeypatch):
    corridos = []
    monkeypatch.setattr(rendimiento.sistema, "ejecutar",
                        lambda cmd, tiempo=None: (corridos.append(cmd), (1, "Acceso denegado."))[1])
    with pytest.raises(RuntimeError, match="Acceso denegado"):
        rendimiento.cambiar_hibernacion("reducir")
    assert len(corridos) == 1          # si el primero falla, no sigue


def test_hibernacion_lee_registro_y_tamano(monkeypatch):
    valores = {"HibernateEnabled": 1, "HiberFileType": None, "HiberbootEnabled": 1}
    monkeypatch.setattr(rendimiento, "_leer_dword", lambda ruta, valor: valores[valor])
    monkeypatch.setattr(rendimiento, "_tamano_en_raiz", lambda n: (6 * GB, r"C:\hiberfil.sys"))
    monkeypatch.setattr(rendimiento, "memoria", lambda: rendimiento.Memoria(16 * GB, 8 * GB))
    monkeypatch.setattr(rendimiento, "tiene_bateria", lambda: True)
    h = rendimiento.hibernacion()
    assert (h.encendida, h.tipo, h.tamano, h.inicio_rapido, h.bateria) == (
        True, "completo", 6 * GB, True, True)
    valores["HibernateEnabled"] = 0
    h = rendimiento.hibernacion()
    assert not h.encendida and h.tamano == 0 and h.texto == "Desactivada"


def test_tamano_en_raiz_lee_el_listado(tmp_path, monkeypatch):
    # se usa una «unidad» falsa: scandir de tmp con la misma forma que la raiz del disco
    (tmp_path / "hiberfil.sys").write_bytes(b"h" * 123)
    real = os.scandir
    monkeypatch.setattr(rendimiento.os, "scandir", lambda _r: real(tmp_path))
    tam, ruta = rendimiento._tamano_en_raiz("HIBERFIL.SYS")
    assert tam == 123 and ruta.lower().endswith("\\hiberfil.sys")
