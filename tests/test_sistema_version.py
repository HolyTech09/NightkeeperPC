"""Papelera sin borrados para siempre, comillas del punto de restauracion y SHA-256 de la
actualizacion. No tocan el sistema: todo lo de Windows se reemplaza con monkeypatch."""
import hashlib
import io

import pytest

from nightkeeper.core import sistema
from nightkeeper.core import version_nueva as vn


# ---------------------------------------------------------------- papelera
def test_cabe_en_papelera_solo_en_disco_fijo_y_si_cabe():
    gb = 1024**3
    assert sistema._cabe_en_papelera(gb, sistema.DRIVE_FIXED, False, 5 * gb)
    assert not sistema._cabe_en_papelera(6 * gb, sistema.DRIVE_FIXED, False, 5 * gb)   # no cabe
    assert not sistema._cabe_en_papelera(1, 2, False, 5 * gb)                          # USB
    assert not sistema._cabe_en_papelera(1, 4, False, 5 * gb)                          # red
    assert not sistema._cabe_en_papelera(1, sistema.DRIVE_FIXED, True, 5 * gb)         # borra directo


def test_a_la_papelera_no_borra_lo_que_no_cabe(tmp_path, monkeypatch):
    chico, grande = tmp_path / "chico.txt", tmp_path / "grande.bin"
    chico.write_bytes(b"x" * 10)
    grande.write_bytes(b"x" * 1000)
    monkeypatch.setattr(sistema, "_papelera_de", lambda r: (sistema.DRIVE_FIXED, False, 100))
    mandadas = []
    monkeypatch.setattr(sistema, "_shell_a_la_papelera", lambda rutas: mandadas.extend(rutas) or True)
    r = sistema.a_la_papelera([chico, grande])
    assert mandadas == [str(chico)]
    assert r.sin_papelera == [str(grande)] and r.ok and not r
    assert grande.exists()


def test_a_la_papelera_todo_bien_es_verdadero(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_text("hola")
    monkeypatch.setattr(sistema, "_papelera_de", lambda r: (sistema.DRIVE_FIXED, False, 10**9))
    monkeypatch.setattr(sistema, "_shell_a_la_papelera", lambda rutas: True)
    r = sistema.a_la_papelera([f])
    assert r and r.sin_papelera == []
    assert sistema.a_la_papelera([tmp_path / "no-existe"])       # nada que hacer: verdadero


def test_a_la_papelera_si_falla_la_consulta_no_borra(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_text("hola")

    def falla(_):
        raise OSError("sin acceso")
    monkeypatch.setattr(sistema, "_papelera_de", falla)
    monkeypatch.setattr(sistema, "_shell_a_la_papelera", lambda rutas: pytest.fail("no debia llamarse"))
    r = sistema.a_la_papelera([f])
    assert not r and r.sin_papelera == [str(f)] and f.exists()


def test_tamano_total_suma_carpetas(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "a").write_bytes(b"x" * 3)
    (tmp_path / "sub" / "b").write_bytes(b"x" * 4)
    assert sistema._tamano_total(str(tmp_path)) == 7
    assert sistema._tamano_total(str(tmp_path / "a")) == 3


# ---------------------------------------------------------------- punto de restauracion
def test_punto_de_restauracion_escapa_apostrofos(monkeypatch):
    scripts = []
    monkeypatch.setattr(sistema, "powershell", lambda s, tiempo=None: scripts.append(s) or "")
    ok, _ = sistema.crear_punto_restauracion("NightkeeperPC: Assassin's Creed")
    assert ok and "-Description 'NightkeeperPC: Assassin''s Creed'" in scripts[0]


# ---------------------------------------------------------------- actualizacion
HUELLA = hashlib.sha256(b"instalador").hexdigest()
URL = "https://github.com/HolyTech09/NightkeeperPC/releases/download/v9.9.9/Instalar.exe"


def test_sha256_del_asset():
    rel = {"assets": [{"name": "Instalar.exe", "digest": "sha256:" + HUELLA.upper()},
                      {"name": "Otro.exe", "digest": "md5:abc"}]}
    assert vn.sha256_del_asset(rel, "Instalar.exe") == HUELLA
    assert vn.sha256_del_asset(rel, "Otro.exe") == ""
    assert vn.sha256_del_asset({"assets": [{"name": "Instalar.exe"}]}, "Instalar.exe") == ""


class _Respuesta(io.BytesIO):
    headers: dict = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _datos(**extra):
    return {"version": "9.9.9", "url": URL, "nombre": "Instalar.exe", "tamano": 10, **extra}


def test_bajar_sin_huella_no_baja_nada(monkeypatch):
    monkeypatch.setattr(vn.urllib.request, "urlopen", lambda *a, **k: pytest.fail("no debia bajar"))
    assert not vn.se_puede_verificar(_datos())
    with pytest.raises(RuntimeError):
        vn.bajar(_datos())


def test_bajar_revisa_la_huella(tmp_path, monkeypatch):
    monkeypatch.setattr(vn.tempfile, "mkdtemp", lambda prefix="": str(tmp_path))
    monkeypatch.setattr(vn.urllib.request, "urlopen", lambda *a, **k: _Respuesta(b"instalador"))
    ruta = vn.bajar(_datos(sha256=HUELLA))
    assert ruta.parent == tmp_path and ruta.read_bytes() == b"instalador"


def test_bajar_con_huella_distinta_borra_y_falla(tmp_path, monkeypatch):
    monkeypatch.setattr(vn.tempfile, "mkdtemp", lambda prefix="": str(tmp_path))
    monkeypatch.setattr(vn.urllib.request, "urlopen", lambda *a, **k: _Respuesta(b"malicioso!"))
    with pytest.raises(RuntimeError, match="SHA-256"):
        vn.bajar(_datos(sha256=HUELLA))
    assert not (tmp_path / "Instalar.exe").exists()
