"""Pruebas del desinstalador (solo logica: no toca el registro ni borra nada real)."""
from pathlib import Path

from nightkeeper.core import desinstalador as des


# ---------------------------------------------------------------- carpeta de instalacion
PROHIBIDAS = [r"C:\Users\Ana", r"C:\Users\Ana\Downloads", r"C:\Users\Ana\Documents",
              r"D:\Datos\Ana\OneDrive", r"C:\Program Files", r"C:\Windows"]


def test_rechaza_carpetas_personales_y_bases():
    for r in PROHIBIDAS:
        assert des._es_prohibida(r, PROHIBIDAS)
    assert des._es_prohibida(r"c:\users\ana\downloads\\", PROHIBIDAS)      # mayusculas y barra


def test_rechaza_ancestros_y_raices():
    assert des._es_prohibida(r"D:\Datos\Ana", PROHIBIDAS)      # contiene la raiz de OneDrive
    assert des._es_prohibida(r"C:\Users", PROHIBIDAS)
    assert des._es_prohibida("D:\\", PROHIBIDAS)
    assert des._es_prohibida("D:", PROHIBIDAS)


def test_acepta_carpeta_de_programa():
    assert not des._es_prohibida(r"C:\Program Files\7-Zip", PROHIBIDAS)
    assert not des._es_prohibida(r"D:\Juegos\Algo", PROHIBIDAS)
    assert not des._es_prohibida(r"C:\Users\Ana\Downloads\Portable", PROHIBIDAS)
    assert not des._es_prohibida(r"C:\Program Files Extra\X", PROHIBIDAS)   # no es prefijo


def test_ubicacion_segura_rechaza_descargas(monkeypatch, tmp_path):
    perfil = tmp_path / "Ana"
    descargas = perfil / "Downloads"
    descargas.mkdir(parents=True)
    programa = perfil / "AppX" / "Programa"
    programa.mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(perfil))
    monkeypatch.setattr(des.perfil, "carpeta", lambda n: perfil / n)
    assert not des._ubicacion_segura(str(descargas))
    assert not des._ubicacion_segura(str(perfil))
    assert des._ubicacion_segura(str(programa))


# ---------------------------------------------------------------- cerrar procesos
def test_lista_de_procesos_lleva_barra_final():
    lista = des._lista_ps([r"C:\Program Files\Microsoft VS Code", "C:\\App\\", r"C:\Juan's"])
    assert lista == r"'C:\Program Files\Microsoft VS Code\','C:\App\','C:\Juan''s\'"


# ---------------------------------------------------------------- respaldo del registro
def test_no_borra_registro_sin_respaldo(monkeypatch, tmp_path):
    monkeypatch.setattr(des.sistema, "carpeta_datos", lambda: tmp_path)
    exportadas = {r"hkcu\software\bien"}
    llamadas = []

    def ejecutar(cmd, tiempo=None):
        llamadas.append(cmd)
        if cmd[:2] == ["reg", "export"]:
            if cmd[2].lower() in exportadas:
                Path(cmd[3]).write_text("Windows Registry Editor Version 5.00\n\n[x]\n",
                                        encoding="utf-16")
                return 0, ""
            return 1, "error"
        return 0, ""

    monkeypatch.setattr(des.sistema, "ejecutar", ejecutar)
    restos = [des.Resto("registro", r"HKCU\Software\Bien"),
              des.Resto("registro", r"HKCU\Software\Mal"),
              des.Resto("valor", r"HKCU\Software\Otra", extra="Run"),
              des.Resto("servicio", "MiServicio")]
    r = des.eliminar_restos(restos, "Prueba")
    borrados = [c for c in llamadas if c[:2] in (["reg", "delete"], ["sc", "delete"])]
    assert borrados == [["reg", "delete", r"HKCU\Software\Bien", "/f", "/reg:64"]]
    assert r.borrados == 1 and len(r.fallidos) == 3
    assert all("no se pudo respaldar" in f for f in r.fallidos)
    assert r.respaldo and Path(r.respaldo).exists()


def test_sin_ningun_respaldo_no_borra_nada(monkeypatch, tmp_path):
    monkeypatch.setattr(des.sistema, "carpeta_datos", lambda: tmp_path)
    llamadas = []
    monkeypatch.setattr(des.sistema, "ejecutar",
                        lambda cmd, tiempo=None: (llamadas.append(cmd), (1, "error"))[1])
    r = des.eliminar_restos([des.Resto("registro", r"HKCU\Software\X")], "Prueba")
    assert not any(c[:2] == ["reg", "delete"] for c in llamadas)
    assert r.borrados == 0 and r.respaldo == "" and len(r.fallidos) == 1
