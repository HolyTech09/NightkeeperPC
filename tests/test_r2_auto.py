"""Ronda 2 (grupo auto): mantenimiento programado, informe por etapas, actualizador y registro."""
import logging
import sys
from types import SimpleNamespace as N

import pytest

from nightkeeper.core import actualizador as ac
from nightkeeper.core import informe, programada, sistema


@pytest.fixture
def datos(tmp_path, monkeypatch):
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    return tmp_path


# ------------------------------------------------------------------ informe por etapas
def test_informe_vale_la_ultima_etapa_y_marca_interrumpidas(datos):
    informe.registrar({"inicio": "2026-12-01T03:00:00", "liberado": 1})
    informe.registrar({"inicio": "2026-12-02T03:00:00", "en_curso": True, "etapa": "limpieza"})
    informe.registrar({"inicio": "2026-12-02T03:00:00", "en_curso": True, "etapa": "actualizar programas",
                       "liberado": 5, "limpiadas": [["Temporales", 5]]})
    cs = informe.corridas()
    assert [c["inicio"][8:10] for c in cs] == ["02", "01"]
    assert cs[0]["etapa"] == "actualizar programas" and informe.resumen(cs[0]).startswith("En curso")
    informe.marcar_interrumpidas()
    c = informe.ultima()
    assert c["interrumpida"] and not c["en_curso"]
    assert informe.resumen(c) == "Se cortó durante: actualizar programas"
    t = informe.texto(c)
    assert "Se cortó durante «actualizar programas»" in t and "✓ Temporales" in t
    assert any("Se cortó" in p for p in informe.problemas(c))
    assert len(informe.corridas()) == 2


def test_pospuesta_no_promete_reintento_de_windows():
    t = informe.texto({"inicio": "2026-12-02T03:00:00", "pospuesta": "se está instalando algo (msiexec)",
                       "esperado_min": 15})
    assert "Windows lo vuelve" not in t and "Se esperó 15 min" in t and "siguiente fecha programada" in t


def test_actualizacion_saltada_se_ve_en_el_informe():
    t = informe.texto({"inicio": "x", "liberado": 0, "limpiadas": [],
                       "actualizacion": {"actualizados": [], "fallidos": {}, "saltados": [["Obs.Obs", "estaba abierto"]]}})
    assert "· Obs.Obs: no se tocó (estaba abierto)" in t and "No había actualizaciones" not in t


# ------------------------------------------------------------------ programada
def test_espera_si_se_esta_instalando_algo_y_luego_sigue(monkeypatch):
    respuestas = iter(["se está instalando algo (msiexec)", "se está instalando algo (msiexec)", ""])
    monkeypatch.setattr(programada, "comprobar_antes", lambda c: next(respuestas))
    esperas = []
    monkeypatch.setattr("time.sleep", esperas.append)
    assert programada._esperar_si_ocupada({}) == ("", 10)
    assert esperas == [300, 300]


def test_espera_tiene_limite_y_bateria_no_espera(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(programada, "comprobar_antes", lambda c: "se está instalando algo (wusa)")
    assert programada._esperar_si_ocupada({}) == ("se está instalando algo (wusa)", 15)
    monkeypatch.setattr(programada, "comprobar_antes", lambda c: "batería baja")
    assert programada._esperar_si_ocupada({}) == ("batería baja", 0)


def _cat(clave, liberado=1):
    return N(clave=clave, nombre=clave, marcada=True, requiere_admin=False, advertencia="",
             abiertos=lambda: [], analizar=lambda: None, limpiar=lambda _: N(liberado=liberado))


def _preparar_corrida(monkeypatch, cats, reinicio=True):
    from nightkeeper.core import historial, limpieza, salud
    monkeypatch.setattr(programada, "_condiciones", lambda: {})
    monkeypatch.setattr(programada, "comprobar_antes", lambda c: "")
    monkeypatch.setattr(programada, "reinicio_pendiente", lambda: reinicio)
    monkeypatch.setattr(historial, "marcas", lambda: {})
    monkeypatch.setattr(historial, "libre", lambda: 0)
    monkeypatch.setattr(historial, "registrar", lambda *a, **k: None)
    monkeypatch.setattr(limpieza, "todas", lambda: cats)
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    monkeypatch.setattr(ac, "correr_automatico", lambda: {})
    monkeypatch.setattr(salud, "revisar", lambda: [])


def test_reinicio_pendiente_solo_salta_windows_update(datos, monkeypatch):
    _preparar_corrida(monkeypatch, [_cat("temp_usuario"), _cat("windows_update"), _cat("entrega")])
    assert programada.correr() == 0
    c = informe.ultima()
    assert not c.get("pospuesta") and not c.get("en_curso")
    assert c["limpiadas"] == [["temp_usuario", 1]]
    assert [n for n, _ in c["saltadas"]] == ["windows_update", "entrega"]
    assert "reinicio pendiente" in c["saltadas"][0][1]


def test_error_a_la_mitad_queda_en_el_informe(datos, monkeypatch):
    _preparar_corrida(monkeypatch, [_cat("temp_usuario")], reinicio=False)
    from nightkeeper.core import historial

    def falla(*a, **k):
        raise RuntimeError("se rompió")
    monkeypatch.setattr(historial, "registrar", falla)
    assert programada.correr() == 1
    c = informe.ultima()
    assert "Error inesperado: se rompió" in c["errores"] and not c.get("en_curso")


def test_comando_con_cuenta_estandar_no_pide_administrador(monkeypatch):
    from nightkeeper.core import perfil
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Program Files\NightkeeperPC\NightkeeperPC.exe")
    monkeypatch.setattr(perfil, "USUARIO_REAL", "")
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    assert programada._comando() == r'"C:\Program Files\NightkeeperPC\NightkeeperPC.exe" --limpieza-programada'
    for usuario, admin in (("ana", True), ("", False)):      # otra cuenta, o la tarea sin elevar
        monkeypatch.setattr(perfil, "USUARIO_REAL", usuario)
        monkeypatch.setattr(sistema, "es_admin", lambda: admin)
        cmd = programada._comando()
        # conhost --headless re-escapa las comillas con \ (cmd.exe no lo entiende): sin «"» dentro
        assert '--headless powershell.exe -NoP -C "' in cmd and cmd.endswith('"')
        dentro = cmd.split('-Command "', 1)[1][:-1]
        assert '"' not in dentro and "$env:__COMPAT_LAYER='RunAsInvoker'" in dentro
        assert ("Start-Process 'C:\\Program Files\\NightkeeperPC\\NightkeeperPC.exe' "
                "'--limpieza-programada'") in dentro
        assert len(cmd) < 261           # limite de /TR en schtasks


def test_reparar_no_le_cambia_la_cuenta_a_la_tarea(monkeypatch):
    xml = "<UserId>{}</UserId><StopOnIdleEnd>true</StopOnIdleEnd>"
    hechas = []
    monkeypatch.setattr(programada, "programar", lambda f, h="12:00": hechas.append((f, h)))
    monkeypatch.setattr(programada, "frecuencia", lambda: "semanal")
    monkeypatch.setattr(programada, "_ids_propios", lambda: {"pc\\ana", "ana", "s-1-5-21-1"})
    monkeypatch.setattr(sistema, "ejecutar", lambda *a, **k: (0, xml.format("S-1-5-21-2")))
    assert not programada.reparar() and not hechas
    monkeypatch.setattr(sistema, "ejecutar", lambda *a, **k: (0, xml.format("S-1-5-21-1")))
    assert programada.reparar() and len(hechas) == 1


def test_programar_no_corta_la_corrida_al_volver_a_usar_la_pc(monkeypatch):
    scripts = []
    monkeypatch.setattr(sistema, "ejecutar", lambda *a, **k: (0, ""))
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    monkeypatch.setattr(sistema, "powershell", lambda s, **k: scripts.append(s) or "")
    programada.programar("semanal")
    assert "StopOnIdleEnd = $false" in scripts[0] and "RunOnlyIfIdle = $true" in scripts[0]


def test_reparar_rehace_solo_las_tareas_viejas(monkeypatch):
    xml = "<StartBoundary>2026-12-03T21:30:00</StartBoundary><ScheduleByWeek/><StopOnIdleEnd>{}</StopOnIdleEnd>"
    hechas = []
    monkeypatch.setattr(programada, "programar", lambda f, h="12:00": hechas.append((f, h)))
    monkeypatch.setattr(sistema, "ejecutar", lambda *a, **k: (0, xml.format("true")))
    assert programada.reparar() and hechas == [("semanal", "21:30")]
    monkeypatch.setattr(sistema, "ejecutar", lambda *a, **k: (0, xml.format("false")))
    assert not programada.reparar() and len(hechas) == 1
    monkeypatch.setattr(sistema, "ejecutar", lambda *a, **k: (1, "no existe"))
    assert not programada.reparar()


# ------------------------------------------------------------------ actualizador
def test_programa_abierto_por_su_carpeta(monkeypatch, tmp_path):
    from nightkeeper.core import desinstalador, limpieza
    code = tmp_path / "Microsoft VS Code"
    obs = tmp_path / "obs-studio"
    monkeypatch.setattr(desinstalador, "_ubicacion_segura", lambda r: True)
    monkeypatch.setattr(limpieza, "abiertos", lambda n: [])
    programas = [N(nombre="Microsoft Visual Studio Code (User)", ubicacion=str(code), desinstalar=""),
                 N(nombre="OBS Studio", ubicacion="", desinstalar=f'"{obs}\\uninstall.exe" /S')]
    vscode = ac.Actualizacion("Microsoft Visual Studio Code (User)", "Microsoft.VisualStudioCode", "1.0", "1.1")
    obsa = ac.Actualizacion("OBS Studio", "OBSProject.OBSStudio", "31.0", "31.1")
    largo = ac.Actualizacion("Microsoft Visual Studio Co…", "Microsoft.VisualStudioCode", "1.0", "1.1")
    assert ac._carpetas(obsa, programas) == [str(obs)]
    assert ac._carpetas(largo, programas) == [str(code)]
    monkeypatch.setattr(ac, "_rutas_procesos", lambda: [str(code / "Code.exe"), str(obs) + " 2\\x.exe"])
    assert ac._abierto(vscode, programas) and not ac._abierto(obsa, programas)
    monkeypatch.setattr(ac, "_rutas_procesos", lambda: [str(obs / "bin" / "64bit" / "obs64.exe")])
    assert ac._abierto(obsa, programas) and not ac._abierto(vscode, programas)
    # sin carpeta conocida: solo por nombre, como antes
    otro = ac.Actualizacion("QqqXyz", "Nadie.QqqXyz", "1.0", "1.1")
    assert not ac._abierto(otro, programas)


def test_carpeta_de_comando():
    assert ac._carpeta_de_comando(r'"C:\Program Files\X\unins000.exe" /SILENT') == r"C:\Program Files\X"
    assert ac._carpeta_de_comando(r"C:\Program Files\X\uninst.exe") == r"C:\Program Files\X"
    assert ac._carpeta_de_comando("MsiExec.exe /X{123}") == ""


def test_actualizar_solo_sin_admin_se_pospone_y_revisa_cada_paquete(datos, monkeypatch):
    monkeypatch.setattr(ac, "politicas", lambda: {**ac.POLITICAS, "automatico": True, "medida": False})
    monkeypatch.setattr(ac, "disponible", lambda: True)
    monkeypatch.setattr(sistema, "es_admin", lambda: False)
    assert ac.correr_automatico() == {"pospuesta": "esta cuenta no es administradora"}
    monkeypatch.setattr(sistema, "es_admin", lambda: True)
    a, b = ac.Actualizacion("A", "X.A", "1", "1.1"), ac.Actualizacion("B", "X.B", "1", "1.1")
    monkeypatch.setattr(ac, "buscar", lambda: [a, b])
    monkeypatch.setattr(ac, "automaticas", lambda lista, pol: lista)
    monkeypatch.setattr(ac, "_abierto", lambda x, programas=None: x is b)     # B se abrio despues
    monkeypatch.setattr(ac, "actualizar", lambda lista: [(x, True, "ok") for x in lista])
    r = ac.correr_automatico()
    assert r["actualizados"] == ["X.A"] and r["saltados"] == [["X.B", "estaba abierto"]]


def test_motivo_fallo_de_la_tarea_de_winget():
    assert ac._motivo_fallo("Running", ac.CORRIENDO, 500) == ""
    assert ac._motivo_fallo("", ac.SIN_CORRER, 500) == ""
    assert ac._motivo_fallo("Ready", ac.SIN_CORRER, 20) == ""
    assert "no arrancó" in ac._motivo_fallo("Ready", ac.SIN_CORRER, 90)
    assert "0x800702E4" in ac._motivo_fallo("Ready", 0x800702E4, 15)
    assert "sin dejar resultado" in ac._motivo_fallo("Ready", 0, 15)


def test_como_usuario_no_espera_a_ciegas(monkeypatch, tmp_path):
    reloj = [0.0]
    falso = N(time=lambda: reloj[0], sleep=lambda s: reloj.__setitem__(0, reloj[0] + s))
    monkeypatch.setattr(ac, "time", falso)
    monkeypatch.setenv("TEMP", str(tmp_path))
    scripts = []
    monkeypatch.setattr(sistema, "powershell", lambda s, **k: scripts.append(s) or "")
    monkeypatch.setattr(ac, "_estado_tarea", lambda r, n: ("Ready", 0x80070005))
    codigo, texto = ac._como_usuario(["upgrade"], 1800, cuenta="PC\\ana")
    assert codigo == 1 and "0x80070005" in texto and reloj[0] < 30
    # nombre de tarea unico, y el mismo al registrarla y al borrarla
    nombre = scripts[0].split("-TaskName '")[1].split("'")[0]
    assert nombre.startswith("Winget del usuario ") and nombre != "Winget del usuario"
    assert f"-TaskName '{nombre}'" in scripts[-1] and "Unregister" in scripts[-1]


# ------------------------------------------------------------------ registro.log
def test_registro_guarda_el_traceback(datos):
    from nightkeeper.core import autoregistro
    log = logging.getLogger("nightkeeper")
    previos = list(log.handlers)
    try:
        ruta = autoregistro.configurar()
        assert ruta == datos / "registro.log" and autoregistro.configurar() == ruta
        try:
            raise ValueError("algo raro")
        except ValueError:
            autoregistro.anotar_error("Prueba")
        for h in log.handlers:
            h.flush()
        texto = ruta.read_text(encoding="utf-8")
        assert "Prueba" in texto and "Traceback" in texto and "ValueError: algo raro" in texto
    finally:
        for h in list(log.handlers):
            if h not in previos:
                h.close()
                log.removeHandler(h)
