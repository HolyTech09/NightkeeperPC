"""Tareas programadas de otros programas en el gestor de inicio (hallazgo 19). Sin tocar el sistema:
el XML es de prueba y PowerShell se reemplaza."""
from __future__ import annotations

import pytest

from nightkeeper.core import escalonado, inicio

NS = 'xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"'


def _xml(disparos: str, comando: str = r'"C:\Program Files\Brave\BraveUpdate.exe"',
         activa: str = "", usuario: str = "S-1-5-18", autor: str = "") -> str:
    ajustes = f"<Settings><Enabled>{activa}</Enabled></Settings>" if activa else "<Settings/>"
    accion = f"<Exec><Command>{comando}</Command><Arguments>/c</Arguments></Exec>" if comando else \
        "<ComHandler><ClassId>{X}</ClassId></ComHandler>"
    return (f'<?xml version="1.0" encoding="UTF-16"?><Task version="1.2" {NS}>'
            f"<RegistrationInfo><Author>{autor}</Author><Description>Actualiza</Description></RegistrationInfo>"
            f"<Triggers>{disparos}</Triggers>"
            f"<Principals><Principal id=\"Author\"><UserId>{usuario}</UserId></Principal></Principals>"
            f"{ajustes}<Actions Context=\"Author\">{accion}</Actions></Task>")


def test_lee_tarea_al_iniciar_sesion():
    d = inicio.leer_tarea_xml(_xml("<LogonTrigger><Enabled>true</Enabled></LogonTrigger>"
                                   "<CalendarTrigger/>", autor="Brave"))
    assert d["disparo"] == "sesion" and d["activa"] and d["sistema"]
    assert d["comando"] == r"C:\Program Files\Brave\BraveUpdate.exe" and d["argumentos"] == "/c"
    assert d["autor"] == "Brave"


def test_arranque_gana_y_desactivada_se_lee():
    d = inicio.leer_tarea_xml(_xml("<LogonTrigger/><BootTrigger/>", activa="false", usuario="Yo"))
    assert d["disparo"] == "arranque" and not d["activa"] and not d["sistema"]


@pytest.mark.parametrize("disparos,comando", [
    ("<CalendarTrigger/>", r"C:\a.exe"),                                   # solo por horario
    ("<LogonTrigger><Enabled>false</Enabled></LogonTrigger>", r"C:\a.exe"),  # disparador apagado
    ("<LogonTrigger/>", ""),                                                # tarea COM
    ("", r"C:\a.exe"),                                                      # sin disparadores
])
def test_ignora_lo_que_no_arranca_solo(disparos, comando):
    assert inicio.leer_tarea_xml(_xml(disparos, comando)) is None


def test_xml_roto_no_truena():
    assert inicio.leer_tarea_xml("<Task><no cierra") is None


def test_excluye_windows_y_propias():
    assert inicio.excluida("\\Microsoft\\Windows\\Defrag\\ScheduledDefrag")
    assert inicio.excluida("\\NightkeeperPC\\Inicio retrasado\\Steam")
    assert inicio.excluida("\\nightkeeperpc\\Limpieza programada")
    assert inicio.excluida("CleanPC\\Inicio retrasado\\X")
    assert not inicio.excluida("\\MicrosoftEdgeUpdateTaskMachineCore{23C8B435-8066-4E21-8041-7D2FB3211E42}")
    assert not inicio.excluida("\\GoogleSystem\\GoogleUpdater\\Tarea")


def test_nombre_visible_quita_guid_sid_y_hex():
    assert inicio.nombre_visible(
        "\\BraveSoftwareUpdateTaskMachineCore{D395EAC5-6E56-4107-82A9-ED1BE5DD4468}") == \
        "Brave Software Update Task Machine Core"
    assert inicio.nombre_visible("\\update-S-1-5-21-628673427-1958790462-1680865222-500") == "update"
    assert inicio.nombre_visible("\\Mozilla\\Zen Agent F0DC299D809B9700") == "Zen Agent"
    assert inicio.nombre_visible("\\Proton VPN NRPT watchdog") == "Proton VPN NRPT watchdog"
    assert inicio.nombre_visible("\\{D395EAC5-6E56-4107-82A9-ED1BE5DD4468}") == \
        "{D395EAC5-6E56-4107-82A9-ED1BE5DD4468}"


def test_partir_ruta():
    assert inicio.partir_ruta("\\A\\B\\Nombre") == ("\\A\\B\\", "Nombre")
    assert inicio.partir_ruta("\\Raiz") == ("\\", "Raiz")


def test_elemento_tarea():
    d = inicio.leer_tarea_xml(_xml("<LogonTrigger/>"))
    e = inicio.elemento_tarea("\\Brave{D395EAC5-6E56-4107-82A9-ED1BE5DD4468}", d, "Brave Software, Inc.")
    assert e.es_tarea and e.activo and e.nombre == "Brave"
    assert e.origen == "Tarea al iniciar sesión · Brave Software, Inc."
    assert e.comando == r'"C:\Program Files\Brave\BraveUpdate.exe" /c'
    assert e.ejecutable == r"C:\Program Files\Brave\BraveUpdate.exe"


def test_lee_carpeta_de_tareas(tmp_path, monkeypatch):
    (tmp_path / "Microsoft" / "Windows").mkdir(parents=True)
    (tmp_path / "Microsoft" / "Windows" / "W").write_text(_xml("<LogonTrigger/>"), encoding="utf-16")
    (tmp_path / "NightkeeperPC").mkdir()
    (tmp_path / "NightkeeperPC" / "Limpieza").write_text(_xml("<LogonTrigger/>"), encoding="utf-16")
    (tmp_path / "Google").mkdir()
    (tmp_path / "Google" / "Updater").write_text(_xml("<LogonTrigger/>"), encoding="utf-16")
    (tmp_path / "Horario").write_text(_xml("<CalendarTrigger/>"), encoding="utf-16")
    (tmp_path / "Vpn").write_text(_xml("<BootTrigger/>", activa="false"), encoding="utf-8")
    monkeypatch.setattr(inicio, "_carpeta_tareas", lambda: tmp_path)
    leidas = dict(inicio._tareas_xml())
    assert set(leidas) == {"\\Google\\Updater", "\\Vpn"}
    assert leidas["\\Vpn"]["disparo"] == "arranque" and not leidas["\\Vpn"]["activa"]


def test_sin_permiso_usa_powershell(monkeypatch):
    def negado():
        raise PermissionError("denegado")
    monkeypatch.setattr(inicio, "_tareas_xml", negado)
    from nightkeeper.core import sistema
    monkeypatch.setattr(sistema, "powershell_json", lambda *a, **k: [
        {"R": "\\Microsoft\\Windows\\X", "E": "x.exe"},
        {"R": "\\Adobe Updater", "B": True, "E": '"C:\\Adobe\\u.exe"', "A": "", "On": False,
         "Au": "Adobe", "U": "SYSTEM"},
        {"R": "\\Sin exe", "E": None}])
    ts = inicio.tareas_al_iniciar()
    assert [t.tarea for t in ts] == ["\\Adobe Updater"]
    assert ts[0].disparo == "arranque" and not ts[0].activo and ts[0].editor == "Adobe"


def test_editores_desde_la_firma(monkeypatch):
    d = inicio.leer_tarea_xml(_xml("<LogonTrigger/>", autor="autor"))
    monkeypatch.setattr(inicio, "_tareas_xml", lambda: [("\\A", d), ("\\B", dict(d))])
    llamadas = []
    monkeypatch.setattr(inicio, "_editor", lambda exe, autor: llamadas.append(exe) or "Firmante S.A.")
    ts = inicio.tareas_al_iniciar(editores=True)
    assert [t.editor for t in ts] == ["Firmante S.A.", "Firmante S.A."]
    assert len(llamadas) == 1                         # un mismo programa se verifica una vez


def test_editor_segun_firma(monkeypatch):
    from nightkeeper.core import firmas
    monkeypatch.setattr(firmas, "firma", lambda r: firmas.Firma("valida", "Google LLC"))
    assert inicio._editor("x", "autor") == "Google LLC"
    monkeypatch.setattr(firmas, "firma", lambda r: firmas.Firma("sin firma"))
    assert inicio._editor("x", "Yo") == "sin firma · Yo"
    monkeypatch.setattr(firmas, "firma", lambda r: firmas.Firma("no existe"))
    assert inicio._editor("x", "Yo") == "el programa ya no existe"


def test_cambiar_tarea_usa_enable_disable(monkeypatch):
    scripts = []
    monkeypatch.setattr(inicio, "_ps", lambda s: scripts.append(s) or "")
    e = inicio.elemento_tarea("\\Google\\Up'date", inicio.leer_tarea_xml(_xml("<LogonTrigger/>")))
    inicio.cambiar(e, False)
    assert not e.activo
    assert scripts[-1].startswith("Disable-ScheduledTask -TaskPath '\\Google\\' -TaskName 'Up''date'")
    inicio.cambiar(e, True)
    assert e.activo and scripts[-1].startswith("Enable-ScheduledTask")


def test_cambiar_tarea_falla_con_texto_corto(monkeypatch):
    def falla(_):
        raise RuntimeError("Access is denied.\n   at line 1\n   more noise")
    monkeypatch.setattr(inicio, "_ps", falla)
    e = inicio.elemento_tarea("\\X", inicio.leer_tarea_xml(_xml("<LogonTrigger/>")))
    with pytest.raises(OSError, match=r"no dejó deshabilitar la tarea\. \(Access is denied\.\)"):
        inicio.cambiar(e, False)
    assert e.activo                                   # no cambio: sigue como estaba


def test_tareas_ajenas_no_se_retrasan_ni_se_borran(monkeypatch):
    monkeypatch.setattr(inicio, "_ps", lambda s: pytest.fail("no debia correr PowerShell"))
    e = inicio.elemento_tarea("\\X", inicio.leer_tarea_xml(_xml("<LogonTrigger/>")))
    with pytest.raises(ValueError):
        inicio.retrasar(e, 30)
    with pytest.raises(ValueError):
        inicio.quitar_retraso(e)


def test_escalonado_no_toma_tareas():
    e = inicio.elemento_tarea("\\X", inicio.leer_tarea_xml(_xml("<LogonTrigger/>")))
    prog = inicio.Elemento("App", '"C:\\Apps\\app.exe"', "Registro", True, 0, "Run")
    assert escalonado.candidatos([e, prog]) == [prog]


def test_listar_sigue_si_fallan_las_tareas(monkeypatch):
    monkeypatch.setattr(inicio, "_valores", lambda *a: [])
    monkeypatch.setattr(inicio, "_carpetas_inicio", lambda: [])
    monkeypatch.setattr(inicio, "_retrasados", lambda *a: [])

    def falla(_):
        raise RuntimeError("PowerShell no respondio")
    monkeypatch.setattr(inicio, "tareas_al_iniciar", falla)
    assert inicio.listar() == []
    monkeypatch.setattr(inicio, "tareas_al_iniciar", lambda ed: pytest.fail("no debia leer tareas"))
    assert inicio.listar(tareas=False) == []
