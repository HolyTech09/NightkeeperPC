"""Pruebas de la ronda 2 (limpieza, duplicados, proyectos, discos). Solo carpetas temporales."""
import os
import time
from pathlib import Path
from types import SimpleNamespace

from nightkeeper.core import discos, duplicados, limpieza, proyectos, sistema


# ---------------------------------------------------------------- %TEMP%: edad minima
def test_reciente_mira_la_creacion_ademas_de_la_modificacion():
    ahora = time.time()
    limite = ahora - 2 * 3600
    extraido = SimpleNamespace(st_mtime=ahora - 5 * 365 * 86400, st_birthtime=ahora - 60, st_ctime=0)
    viejo = SimpleNamespace(st_mtime=ahora - 86400, st_birthtime=ahora - 86400, st_ctime=0)
    assert limpieza._reciente(extraido, limite)
    assert not limpieza._reciente(viejo, limite)


def test_analizar_no_toma_lo_recien_extraido_con_fecha_vieja(tmp_path):
    f = tmp_path / "setup.dll"
    f.write_bytes(b"x" * 10)
    viejo = time.time() - 3 * 365 * 86400
    os.utime(f, (viejo, viejo))                 # como lo deja 7-Zip: fecha original del zip
    c = limpieza.Categoria("prueba", "Prueba", "", [(str(tmp_path), "contenido")], edad_minima_horas=2)
    assert c.analizar().archivos == []


def test_no_quita_carpetas_vacias_recien_creadas(tmp_path):
    (tmp_path / "nueva").mkdir()
    limpieza._quitar_carpetas_vacias(tmp_path, 2)
    assert (tmp_path / "nueva").is_dir()
    limpieza._quitar_carpetas_vacias(tmp_path)      # sin edad minima (winapp2): se quita
    assert not (tmp_path / "nueva").exists()


# ---------------------------------------------------------------- duplicados
def _entrada(link=False, junction=False):
    return SimpleNamespace(is_symlink=lambda: link, is_junction=lambda: junction)


def test_entra_en_carpetas_de_onedrive_pero_no_en_uniones():
    nube = SimpleNamespace(st_file_attributes=0x400 | 0x10, st_reparse_tag=0x9000601A)
    union = SimpleNamespace(st_file_attributes=0x400 | 0x10, st_reparse_tag=0xA0000003)
    normal = SimpleNamespace(st_file_attributes=0x10, st_reparse_tag=0)
    assert not duplicados._es_enlace(_entrada(), nube)
    assert duplicados._es_enlace(_entrada(junction=True), union)
    assert duplicados._es_enlace(_entrada(), union)          # aunque is_junction no lo diga
    assert not duplicados._es_enlace(_entrada(), normal)


def test_duplicados_sin_papelera_da_un_error_por_ruta(tmp_path, monkeypatch):
    a, b = tmp_path / "a.bin", tmp_path / "b.bin"
    for p in (a, b):
        p.write_bytes(b"1" * 100)
    g = duplicados.Grupo(100, [duplicados.Archivo(str(a), 100, a.stat().st_mtime),
                               duplicados.Archivo(str(b), 100, b.stat().st_mtime)])
    monkeypatch.setattr(sistema, "a_la_papelera",
                        lambda rutas: sistema.ResultadoPapelera(True, list(rutas)))
    n, bytes_, errores = duplicados.a_la_papelera([g], [g.archivos[1]])
    assert (n, bytes_) == (0, 0)
    assert len(errores) == 1 and "no se tocó" in errores[0] and str(b) in errores[0]


# ---------------------------------------------------------------- proyectos
def test_modelos_van_a_la_papelera_no_se_borran(tmp_path, monkeypatch):
    m = tmp_path / "models--x--y"
    m.mkdir()
    (m / "pesos.bin").write_bytes(b"0" * 1000)
    mandados = []
    monkeypatch.setattr(sistema, "a_la_papelera",
                        lambda rutas: (mandados.extend(rutas), sistema.ResultadoPapelera(True))[1])
    monkeypatch.setattr(proyectos.shutil, "rmtree", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    c = proyectos.Candidato("modelo", str(m), 1000, "x/y", "", 0, marcado=True)
    liberado, errores = proyectos.borrar([c])
    assert mandados == [str(m)]
    assert liberado == 0 and errores == []         # el falso no lo movio: no se cuenta


def test_modelo_que_no_cabe_en_la_papelera_no_se_toca(tmp_path, monkeypatch):
    m = tmp_path / "models--x--y"
    m.mkdir()
    (m / "pesos.bin").write_bytes(b"0" * 5000)
    monkeypatch.setattr(sistema, "a_la_papelera",
                        lambda rutas: sistema.ResultadoPapelera(True, list(rutas)))
    c = proyectos.Candidato("modelo", str(m), 5000, "x/y", "", 0, marcado=True)
    liberado, errores = proyectos.borrar([c])
    assert liberado == 0 and m.is_dir()
    assert "no se tocó" in errores[0]


def test_borrado_a_medias_cuenta_solo_lo_liberado(tmp_path, monkeypatch):
    d = tmp_path / "node_modules"
    d.mkdir()
    (d / "a").write_bytes(b"0" * 300)
    (d / "b").write_bytes(b"0" * 700)
    monkeypatch.setattr(proyectos.shutil, "rmtree", lambda ruta, **k: os.remove(Path(ruta) / "a"))
    c = proyectos.Candidato("dependencias", str(d), 1000, "p", "", 0, marcado=True)
    liberado, errores = proyectos.borrar([c])
    assert liberado == 300
    assert "en uso" in errores[0]


# ---------------------------------------------------------------- discos
def test_guion_diskpart_con_acentos_no_pone_signos(monkeypatch):
    monkeypatch.setattr(discos, "_ruta_corta", lambda r: r)
    guion, cod = discos._guion_diskpart(r"C:\Users\José\AppData\ext4.vhdx")
    assert "José" in guion and "?" not in guion
    guion.encode(cod)                                 # se puede escribir sin perder letras


def test_guion_diskpart_usa_la_ruta_corta(monkeypatch):
    monkeypatch.setattr(discos, "_ruta_corta", lambda r: r"C:\Users\JOSE~1\ext4.vhdx")
    guion, cod = discos._guion_diskpart(r"C:\Users\José\ext4.vhdx")
    assert cod == "ascii" and "JOSE~1" in guion


def test_guion_diskpart_imposible(monkeypatch):
    monkeypatch.setattr(discos, "_ruta_corta", lambda r: r)
    assert discos._guion_diskpart("C:\\Users\\\u65e5\u672c\\x.vhdx") is None
