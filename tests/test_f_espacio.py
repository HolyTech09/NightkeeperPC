"""Analizador de espacio: recorrido, árbol, «grandes y viejos», quitar y rutas protegidas."""
import os
import time

import pytest

from nightkeeper.core import espacio


def _archivo(ruta, tam, dias=0):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "wb") as f:
        f.truncate(tam)
    if dias:
        t = time.time() - dias * 86400
        os.utime(ruta, (t, t))
    return ruta


@pytest.fixture
def arbol(tmp_path):
    _archivo(tmp_path / "a" / "uno.bin", 3000)
    _archivo(tmp_path / "a" / "b" / "dos.bin", 5000)
    _archivo(tmp_path / "c" / "tres.bin", 1000)
    _archivo(tmp_path / "suelto.txt", 10)
    (tmp_path / "vacia").mkdir()
    return tmp_path


def test_suma_carpetas_de_las_hojas_a_la_raiz(arbol):
    r = espacio.analizar(arbol)
    assert r.raiz.tamano == 9010 and r.archivos == 4 and r.carpetas == 4
    a = espacio.buscar(r.raiz, str(arbol / "a"))
    assert a.tamano == 8000 and a.archivos == 2 and a.propio == 3000 and a.carpetas == 1
    # ordenados de mayor a menor, con los archivos sueltos como una fila más
    assert [h.nombre for h in r.raiz.hijos][:2] == ["a", "c"]
    sueltos = [h for h in r.raiz.hijos if h.sueltos]
    assert len(sueltos) == 1 and sueltos[0].tamano == 10
    assert [h.fila for h in r.raiz.hijos] == list(range(len(r.raiz.hijos)))
    assert abs(a.porcentaje() - 100 * 8000 / 9010) < 0.01
    assert [x.tamano for x in r.grandes] == [5000, 3000, 1000, 10]
    assert not r.cancelado


def test_top_de_archivos_se_queda_con_los_mas_grandes(tmp_path, monkeypatch):
    monkeypatch.setattr(espacio, "TOP_ARCHIVOS", 3)
    for i in range(10):
        _archivo(tmp_path / f"f{i}.bin", (i + 1) * 100)
    r = espacio.analizar(tmp_path)
    assert [a.tamano for a in r.grandes] == [1000, 900, 800]


def test_no_sigue_uniones(tmp_path):
    _winapi = pytest.importorskip("_winapi")
    _archivo(tmp_path / "real" / "x.bin", 4000)
    _winapi.CreateJunction(str(tmp_path / "real"), str(tmp_path / "union"))
    r = espacio.analizar(tmp_path)
    assert r.raiz.tamano == 4000 and r.archivos == 1
    assert espacio.buscar(r.raiz, str(tmp_path / "union")) is None


def test_cancelar_devuelve_lo_que_llevaba(arbol):
    r = espacio.analizar(arbol, cancelado=lambda: True)
    assert r.cancelado and r.archivos == 0


def test_avisa_el_avance(arbol):
    datos = []
    espacio.analizar(arbol, avisar=datos.append, cada=0)
    assert datos and {"archivos", "carpetas", "bytes", "actual"} <= set(datos[-1])


def test_carpeta_sin_permiso_no_tumba_el_analisis(arbol, monkeypatch):
    real = os.scandir
    prohibida = str(arbol / "c")

    def scandir(ruta):
        if str(ruta) == prohibida:
            raise PermissionError(5, "Acceso denegado")
        return real(ruta)

    monkeypatch.setattr(espacio.os, "scandir", scandir)
    r = espacio.analizar(arbol)
    assert r.sin_acceso == 1 and r.raiz.tamano == 8010
    assert espacio.buscar(r.raiz, prohibida).sin_acceso


def test_grandes_y_viejos(tmp_path, monkeypatch):
    monkeypatch.setattr(espacio, "MINIMO_VIEJO", 1000)
    monkeypatch.setattr(espacio, "protector", lambda: (lambda r: ""))
    _archivo(tmp_path / "viejo.iso", 5000, dias=400)
    _archivo(tmp_path / "nuevo.iso", 6000)
    _archivo(tmp_path / "viejo_chico.txt", 500, dias=400)
    r = espacio.analizar(tmp_path)
    # st_birthtime es de hoy (se acaba de crear): «viejo» cuenta lo más reciente de las dos fechas
    hoy = time.time()
    assert r.viejos(12, 1000, ahora=hoy) == []
    assert [a.nombre for a in r.viejos(12, 1000, ahora=hoy + 400 * 86400)] == ["nuevo.iso", "viejo.iso"]
    assert [a.nombre for a in r.viejos(12, 5500, ahora=hoy + 400 * 86400)] == ["nuevo.iso"]


def test_viejos_usa_la_fecha_de_modificacion(monkeypatch):
    monkeypatch.setattr(espacio, "protector", lambda: (lambda r: ""))
    ahora = 1_800_000_000
    res = espacio.Resultado(espacio.Nodo("x", "D:\\x"), [], [
        espacio.Archivo("D:\\x\\a.iso", 900, ahora - 13 * espacio.MES),
        espacio.Archivo("D:\\x\\b.iso", 800, ahora - 2 * espacio.MES)])
    assert [a.nombre for a in res.viejos(12, 100, ahora)] == ["a.iso"]
    assert [a.nombre for a in res.viejos(1, 100, ahora)] == ["a.iso", "b.iso"]


def test_quitar_carpeta_descuenta_a_sus_ancestros(arbol):
    r = espacio.analizar(arbol)
    assert r.quitar(str(arbol / "a" / "b"))
    a = espacio.buscar(r.raiz, str(arbol / "a"))
    assert a.tamano == 3000 and a.archivos == 1 and a.carpetas == 0
    assert r.raiz.tamano == 4010 and r.archivos == 3
    assert espacio.buscar(r.raiz, str(arbol / "a" / "b")) is None
    assert all("dos.bin" not in x.ruta for x in r.grandes)


def test_quitar_archivo_actualiza_carpeta_y_sueltos(arbol):
    r = espacio.analizar(arbol)
    assert r.quitar(str(arbol / "a" / "uno.bin"))
    a = espacio.buscar(r.raiz, str(arbol / "a"))
    assert a.tamano == 5000 and a.propio == 0 and r.raiz.tamano == 6010
    sueltos = [h for h in a.hijos if h.sueltos][0]
    assert sueltos.tamano == 0 and sueltos.archivos == 0
    # un archivo que no está en las listas: no se sabe su tamaño, no se toca nada
    assert not r.quitar(str(arbol / "c" / "otro.bin"))
    assert r.raiz.tamano == 6010


def test_buscar_en_la_raiz_de_un_disco():
    raiz = espacio.Nodo("C:", "C:\\")
    u = espacio.Nodo("Users", "C:\\Users", raiz)
    raiz.hijos.append(u)
    assert espacio.buscar(raiz, "c:\\users") is u
    assert espacio.buscar(raiz, "C:\\") is raiz
    assert espacio.buscar(raiz, "D:\\Users") is None


@pytest.fixture
def entorno(monkeypatch, tmp_path):
    perfil = "C:\\Users\\ana"
    for k, v in {"SystemDrive": "C:", "SystemRoot": "C:\\Windows", "ProgramFiles": "C:\\Program Files",
                 "ProgramFiles(x86)": "C:\\Program Files (x86)", "ProgramW6432": "C:\\Program Files",
                 "ProgramData": "C:\\ProgramData", "USERPROFILE": perfil,
                 "LOCALAPPDATA": perfil + "\\AppData\\Local", "APPDATA": perfil + "\\AppData\\Roaming"}.items():
        monkeypatch.setenv(k, v)
    for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(k, raising=False)
    from nightkeeper.core import perfil as mod_perfil
    from pathlib import Path
    monkeypatch.setattr(mod_perfil, "carpeta", lambda n: Path(perfil) / n)


@pytest.mark.parametrize("ruta", [
    "C:\\", "D:\\", "C:\\Windows", "c:\\windows\\system32\\drivers", "C:\\Program Files\\App",
    "C:\\Program Files (x86)", "C:\\ProgramData\\Microsoft", "C:\\Users", "C:\\Users\\ana",
    "C:\\Users\\otro", "C:\\Users\\Public", "C:\\Users\\ana\\Documents", "C:\\Users\\ana\\AppData",
    "C:\\Users\\ana\\AppData\\Local", "C:\\pagefile.sys", "D:\\hiberfil.sys",
    "C:\\Users\\ana\\AppData\\Local\\NightkeeperPC", "C:\\Users\\ana\\Documents\\NightkeeperPC",
    "C:\\$Recycle.Bin\\S-1-5"])
def test_protegidas(entorno, ruta):
    assert espacio.protegida(ruta)


@pytest.mark.parametrize("ruta", [
    "C:\\Users\\ana\\Downloads\\instalador.exe", "C:\\Users\\ana\\Videos\\viejo",
    "C:\\Users\\ana\\AppData\\Local\\pip\\cache", "D:\\Juegos\\viejo", "C:\\Users\\otro\\Downloads\\x.iso",
    "C:\\WindowsViejo"])
def test_no_protegidas(entorno, ruta):
    assert espacio.protegida(ruta) == ""
    assert espacio.protector()(ruta) == ""


def test_viejos_no_ofrece_lo_protegido(entorno):
    res = espacio.Resultado(espacio.Nodo("C:", "C:\\"), [], [
        espacio.Archivo(r"C:\Windows\MEMORY.DMP", 900, 0),
        espacio.Archivo(r"C:\Users\ana\Downloads\viejo.iso", 800, 0)])
    assert [a.nombre for a in res.viejos(12, 100)] == ["viejo.iso"]


def test_nombres_cortos_no_se_saltan_la_proteccion(entorno, monkeypatch):
    largos = {r"C:\PROGRA~1\App": r"C:\Program Files\App"}
    monkeypatch.setattr(espacio, "_largo", lambda r: largos.get(r, r))
    assert espacio.protegida(r"C:\PROGRA~1\App")


@pytest.mark.parametrize("ruta", [
    r"C:\Users\otro\NTUSER.DAT", r"C:\Users\otro\ntuser.dat.LOG1",
    r"C:\Users\otro\AppData\Local\Microsoft\Windows\UsrClass.dat",
    r"D:\$RECYCLE.BIN\S-1-5-21", r"E:\System Volume Information\x"])
def test_registro_de_usuario_y_papeleras_de_otros_discos(entorno, ruta):
    assert espacio.protegida(ruta)


def test_una_union_no_se_salta_la_proteccion(entorno, monkeypatch):
    # D:\atajo es una union que apunta a C:\ProgramData: lo de adentro es del sistema
    uniones = {r"d:\atajo": r"C:\ProgramData", r"d:\atajo\app": r"C:\ProgramData\App"}
    monkeypatch.setattr(espacio.os.path, "realpath",
                        lambda r, **_: uniones.get(os.path.normcase(r).rstrip("\\"), r))
    monkeypatch.setattr(espacio, "_es_union", lambda r: r == r"d:\atajo")
    assert espacio.protegida(r"D:\atajo\App")
    assert espacio.protector()(r"D:\atajo\App\datos.bin")
    assert espacio.protegida(r"D:\atajo")          # la union misma
    assert espacio.protegida(r"D:\Juegos\viejo") == ""
