"""Limpieza programada: una tarea de Windows abre NightkeeperPC sin ventana y limpia lo que el usuario
dejo marcado en «Limpieza». Corre con la cuenta de quien tiene la sesion abierta, asi en PCs
donde el administrador es otra cuenta limpia el perfil correcto (lo de administrador se salta
si esa cuenta no es administradora)."""
from __future__ import annotations

import os
import sys

from . import historial, limpieza, perfil, sistema

TAREA = r"\NightkeeperPC\Limpieza programada"
FRECUENCIAS = {"diaria": ["/SC", "DAILY"], "semanal": ["/SC", "WEEKLY", "/D", "SUN"],
               "mensual": ["/SC", "MONTHLY", "/D", "1"]}
NOMBRES = {"": "Apagada", "diaria": "Cada día", "semanal": "Cada semana (domingo)",
           "mensual": "Cada mes (día 1)"}
NUNCA_SOLAS = {"papelera"}       # vaciar la papelera sin preguntar puede sorprender


def _comando() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --limpieza-programada'
    exe = sys.executable
    if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
        exe = exe[:-10] + "pythonw.exe"
    app = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "app.py")
    return f'"{exe}" "{app}" --limpieza-programada'


def _cuenta() -> str:
    dominio = os.environ.get("USERDOMAIN", "")
    usuario = perfil.USUARIO_REAL or os.environ.get("USERNAME", "")
    if perfil.USUARIO_REAL:
        try:
            dominio = perfil._usuario_sesion()[0] or dominio
        except Exception:     # noqa: BLE001
            pass
    return f"{dominio}\\{usuario}" if dominio else usuario


def frecuencia() -> str:
    codigo, salida = sistema.ejecutar(["schtasks", "/Query", "/TN", TAREA, "/XML"], 30)
    if codigo:
        return ""
    s = salida.lower()
    if "<schedulebymonth>" in s:
        return "mensual"
    if "<schedulebyweek>" in s:
        return "semanal"
    return "diaria" if "<schedulebyday>" in s else "semanal"


def programar(frec: str, hora: str = "12:00") -> str:
    """Crea o quita la tarea. Devuelve un texto para mostrar."""
    if not frec:
        sistema.ejecutar(["schtasks", "/Delete", "/TN", TAREA, "/F"], 30)
        return "Limpieza automática apagada."
    cmd = ["schtasks", "/Create", "/TN", TAREA, "/TR", _comando(), *FRECUENCIAS[frec], "/ST", hora,
           "/RU", _cuenta(), "/IT", "/F"]
    if sistema.es_admin():          # el .exe pide administrador: la tarea corre ya elevada
        cmd += ["/RL", "HIGHEST"]
    codigo, salida = sistema.ejecutar(cmd, 60)
    if codigo:
        raise RuntimeError(salida.strip() or "Windows no dejó crear la tarea.")
    try:
        # Si la PC estaba apagada, correr al prenderla; tambien con bateria (laptops).
        # Y solo con la PC sin usar 10 min (espera hasta 8 h): asi nunca choca con el arranque
        # ni con quien la esta usando. Si se vuelve a usar, se detiene y reintenta despues.
        # (Experimento E2: elegir «la mejor hora» con el historial generalizaba peor que esto.)
        sistema.powershell(
            r"$t = Get-ScheduledTask -TaskPath '\NightkeeperPC\' -TaskName 'Limpieza programada';"
            "$t.Settings.StartWhenAvailable = $true;"
            "$t.Settings.DisallowStartIfOnBatteries = $false;"
            "$t.Settings.StopIfGoingOnBatteries = $false;"
            "$t.Settings.RunOnlyIfIdle = $true;"
            "$t.Settings.IdleSettings.IdleDuration = 'PT10M';"
            "$t.Settings.IdleSettings.WaitTimeout = 'PT8H';"
            "$t.Settings.IdleSettings.StopOnIdleEnd = $true;"
            "$t.Settings.IdleSettings.RestartOnIdle = $true;"
            "Set-ScheduledTask -InputObject $t | Out-Null", tiempo=60)
    except Exception:     # noqa: BLE001
        pass
    return (f"Limpieza automática: {NOMBRES[frec].lower()} desde las {hora}, en cuanto la PC lleve "
            "10 minutos sin usarse. Si está apagada, se hace después de prenderla, también cuando "
            "nadie la esté usando.")


TAREA_VIEJA = r"\CleanPC\Limpieza programada"      # cuando la app se llamaba CleanPC


def migrar_de_cleanpc() -> bool:
    """Si existe la tarea vieja, la recrea con el nombre y el ejecutable nuevos y la borra."""
    codigo, salida = sistema.ejecutar(["schtasks", "/Query", "/TN", TAREA_VIEJA, "/XML"], 30)
    if codigo:
        return False
    s = salida.lower()
    frec = ("mensual" if "<schedulebymonth>" in s else "diaria" if "<schedulebyday>" in s
            else "semanal")
    programar(frec)
    sistema.ejecutar(["schtasks", "/Delete", "/TN", TAREA_VIEJA, "/F"], 30)
    return True


def _condiciones() -> dict:
    """Como estaba la PC al empezar (para evaluar despues cuando conviene correr)."""
    import ctypes
    k = ctypes.windll.kernel32
    k.GetTickCount64.restype = ctypes.c_ulonglong

    class Energia(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_byte), ("bat", ctypes.c_byte), ("pct", ctypes.c_byte),
                    ("r", ctypes.c_byte), ("seg", ctypes.c_ulong), ("total", ctypes.c_ulong)]

    e = Energia()
    k.GetSystemPowerStatus(ctypes.byref(e))
    return {"minutos_desde_arranque": round(k.GetTickCount64() / 60000, 1),
            "con_corriente": e.ac == 1, "bateria_pct": None if e.pct == -1 or e.pct == 255 else e.pct}


def comprobar_antes(condiciones: dict) -> str:
    """Comprobacion previa (idea de Tron, Sophia y Winget-AutoUpdate): motivo para posponer, o "".
    Correr con un reinicio pendiente o a media instalacion es lo que mas rompe Windows."""
    import winreg
    for ruta in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"):
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta, 0,
                                           winreg.KEY_READ | winreg.KEY_WOW64_64KEY))
            return "Windows tiene un reinicio pendiente"
        except OSError:
            pass
    ocupados = limpieza.abiertos(("TiWorker", "msiexec", "setup", "wusa", "DismHost"))
    if ocupados:
        return "se está instalando algo (" + ", ".join(ocupados) + ")"
    if condiciones.get("con_corriente") is False and (condiciones.get("bateria_pct") or 100) < 30:
        return "batería baja"
    return ""


def correr() -> int:
    """Lo que hace la tarea: limpia lo marcado (sin la papelera), actualiza si se pidio, revisa
    los discos y deja un informe de todo (Panel → Ver historial → Mantenimiento automático)."""
    import time
    from . import informe
    from .. import __version__
    t0 = time.time()
    try:
        condiciones = _condiciones()
    except Exception:     # noqa: BLE001
        condiciones = {}
    corrida = {"inicio": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t0)),
               "version": __version__, **condiciones}
    motivo = comprobar_antes(condiciones)
    if motivo:
        informe.registrar(corrida | {"pospuesta": motivo})
        return 1          # la tarea queda como fallida y Windows la reintenta en la siguiente
    errores: list[str] = []
    marcas = historial.marcas()
    admin = sistema.es_admin()
    try:
        todas = limpieza.todas()
    except Exception as e:     # noqa: BLE001
        todas, errores = [], [f"No se pudieron leer las categorías de limpieza: {e}"]
    elegidas = [c for c in todas
                if marcas.get(c.clave, c.marcada) and c.clave not in NUNCA_SOLAS
                and not c.clave.startswith("cookies_") and not getattr(c, "advertencia", "")]
    antes = historial.libre()
    total, limpiadas, saltadas, fallidas = 0, [], [], []
    for c in elegidas:
        if c.requiere_admin and not admin:
            saltadas.append([c.nombre, "necesita administrador"])
            continue
        try:
            abiertos = c.abiertos()
            if abiertos:
                saltadas.append([c.nombre, "estaba abierto: " + ", ".join(abiertos)])
                continue
            r = c.limpiar(c.analizar())
            total += r.liberado
            if r.liberado:
                limpiadas.append([c.nombre, r.liberado])
        except Exception as e:     # noqa: BLE001 - una categoria que falla no detiene las demas
            fallidas.append([c.nombre, str(e) or type(e).__name__])
    historial.registrar("Programada", total, antes, [n for n, _ in limpiadas])
    corrida |= {"liberado": total, "limpiadas": limpiadas, "saltadas": saltadas, "fallidas": fallidas}
    try:          # actualizar programas, si el usuario lo activo (politicas en actualizador.json)
        from . import actualizador
        corrida["actualizacion"] = actualizador.correr_automatico()
    except Exception as e:     # noqa: BLE001
        errores.append(f"Actualizar programas falló: {e}")
    try:          # foto de la salud de los discos (historial SMART; el panel avisa si algo empeora)
        from . import salud
        corrida["discos"] = [f"{d.nombre}: {d.detalle or d.salud}" + (
            f" ({'; '.join(d.cambios)})" if d.cambios else "") for d in salud.revisar() if d.alerta]
    except Exception as e:     # noqa: BLE001
        errores.append(f"No se pudo revisar la salud de los discos: {e}")
    corrida["duracion_s"] = round(time.time() - t0, 1)
    if errores:
        corrida["errores"] = errores
    informe.registrar(corrida)
    return 0
