"""Limpieza programada: una tarea de Windows abre NightkeeperPC sin ventana y limpia lo que el usuario
dejo marcado en «Limpieza». Corre con la cuenta de quien tiene la sesion abierta, asi en PCs
donde el administrador es otra cuenta limpia el perfil correcto (lo de administrador se salta
si esa cuenta no es administradora).

El .exe pide administrador en su manifiesto: con una cuenta estandar Windows no lo dejaria
arrancar desde la tarea (error 740: nadie ve el aviso de UAC). Por eso, en ese caso, la tarea lo
abre con __COMPAT_LAYER=RunAsInvoker: arranca con los permisos de esa cuenta y lo de
administrador queda en «saltadas». (La otra salida, correr la tarea con la cuenta del
administrador, pediria guardar su contraseña o correria fuera de la sesion, sin el perfil del
usuario.)"""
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
        if not perfil.USUARIO_REAL and sistema.es_admin():
            return f'"{sys.executable}" --limpieza-programada'
        # la cuenta de la sesion puede no ser administradora (o la tarea no queda elevada):
        # ver el docstring del modulo. conhost --headless vuelve a armar los argumentos con
        # comillas escapadas con \, que cmd.exe no entiende; PowerShell si, por eso no es cmd.
        conhost = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "conhost.exe")
        exe = sys.executable.replace("'", "''")
        return (f'"{conhost}" --headless powershell.exe -NoP -C "'
                f"$env:__COMPAT_LAYER='RunAsInvoker';(Start-Process '{exe}' '--limpieza-programada' "
                '-PassThru -NoNewWindow).WaitForExit()"')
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
        return "Mantenimiento automático apagado."
    cmd = ["schtasks", "/Create", "/TN", TAREA, "/TR", _comando(), *FRECUENCIAS[frec], "/ST", hora,
           "/RU", _cuenta(), "/IT", "/F"]
    if sistema.es_admin():          # el .exe pide administrador: la tarea corre ya elevada
        cmd += ["/RL", "HIGHEST"]
    codigo, salida = sistema.ejecutar(cmd, 60)
    if codigo:
        raise RuntimeError(salida.strip() or "Windows no dejó crear la tarea.")
    try:
        # Si la PC estaba apagada, correr al prenderla; tambien con bateria (laptops).
        # Y solo empezar con la PC sin usar 10 min (espera hasta 8 h): asi nunca choca con el
        # arranque ni con quien la esta usando. Ya empezada NO se detiene si se vuelve a usar:
        # cortarla a la mitad mataria tambien el instalador que winget dejo corriendo.
        # (Experimento E2: elegir «la mejor hora» con el historial generalizaba peor que esto.)
        sistema.powershell(
            r"$t = Get-ScheduledTask -TaskPath '\NightkeeperPC\' -TaskName 'Limpieza programada';"
            "$t.Settings.StartWhenAvailable = $true;"
            "$t.Settings.DisallowStartIfOnBatteries = $false;"
            "$t.Settings.StopIfGoingOnBatteries = $false;"
            "$t.Settings.RunOnlyIfIdle = $true;"
            "$t.Settings.IdleSettings.IdleDuration = 'PT10M';"
            "$t.Settings.IdleSettings.WaitTimeout = 'PT8H';"
            "$t.Settings.IdleSettings.StopOnIdleEnd = $false;"
            "$t.Settings.IdleSettings.RestartOnIdle = $false;"
            "Set-ScheduledTask -InputObject $t | Out-Null", tiempo=60)
    except Exception:     # noqa: BLE001
        pass
    return (f"Mantenimiento automático: {NOMBRES[frec].lower()} desde las {hora}, en cuanto la PC lleve "
            "10 minutos sin usarse. Si está apagada, se hace después de prenderla, también cuando "
            "nadie la esté usando.")


def _ids_propios() -> set[str]:
    """Como puede aparecer en <UserId> la cuenta con la que se crearia la tarea."""
    cuenta = _cuenta()
    ids = {cuenta.lower(), cuenta.split("\\")[-1].lower()}
    try:
        ids.add((perfil.SID_REAL or perfil._sid_de(cuenta) or "").lower())
    except Exception:     # noqa: BLE001
        pass
    return ids - {""}


def reparar() -> bool:
    """Rehace la tarea si la creo una version anterior: la que se detenia al volver a usar la PC
    o la que no podia arrancar con una cuenta estandar. True si la rehizo."""
    import re
    codigo, salida = sistema.ejecutar(["schtasks", "/Query", "/TN", TAREA, "/XML"], 30)
    if codigo:
        return False
    s = salida.lower()
    dueno = re.search(r"<userid>([^<]*)</userid>", s)
    if dueno and dueno.group(1).strip() not in _ids_propios():
        return False          # la creo otra cuenta: rehacerla la pasaria a esta
    vieja = "<stoponidleend>true" in s or bool(
        getattr(sys, "frozen", False) and perfil.USUARIO_REAL and "runasinvoker" not in s)
    if not vieja:
        return False
    hora = re.search(r"<startboundary>[^<]*t(\d\d:\d\d)", s)
    programar(frecuencia() or "semanal", hora.group(1) if hora else "12:00")
    return True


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


# Con un reinicio pendiente solo se saltan las categorias que tocan Windows Update; el resto
# de la limpieza no tiene que ver. (Con Inicio rapido, «Apagar» no quita el reinicio pendiente
# y posponer todo podia durar semanas.)
REQUIEREN_REINICIO = {"windows_update", "entrega"}
ESPERAS = (300, 300, 300)        # si se esta instalando algo: volver a mirar 3 veces, cada 5 min


def reinicio_pendiente() -> bool:
    import winreg
    for ruta in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"):
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta, 0,
                                           winreg.KEY_READ | winreg.KEY_WOW64_64KEY))
            return True
        except OSError:
            pass
    return False


def comprobar_antes(condiciones: dict) -> str:
    """Comprobacion previa (idea de Tron, Sophia y Winget-AutoUpdate): motivo para posponer, o "".
    Correr a media instalacion es lo que mas rompe Windows. El reinicio pendiente no pospone
    todo: ver REQUIEREN_REINICIO."""
    ocupados = limpieza.abiertos(("TiWorker", "msiexec", "setup", "wusa", "DismHost"))
    if ocupados:
        return "se está instalando algo (" + ", ".join(ocupados) + ")"
    if condiciones.get("con_corriente") is False and (condiciones.get("bateria_pct") or 100) < 30:
        return "batería baja"
    return ""


def _esperar_si_ocupada(condiciones: dict) -> tuple[str, int]:
    """(motivo para posponer o "", minutos esperados). Si se esta instalando algo, espera un rato
    y vuelve a mirar antes de rendirse; con bateria baja no espera."""
    import time
    esperado = 0
    motivo = comprobar_antes(condiciones)
    for espera in ESPERAS:
        if not motivo or motivo == "batería baja":
            break
        time.sleep(espera)
        esperado += espera
        motivo = comprobar_antes(condiciones)
    return motivo, round(esperado / 60)


def correr() -> int:
    """Lo que hace la tarea: limpia lo marcado (sin la papelera), actualiza si se pidio, revisa
    los discos y deja un informe de todo (Panel → Ver historial → Mantenimiento automático).
    El informe se guarda por etapas: si la corrida se corta, queda como «interrumpida»."""
    import logging
    import time
    from . import informe
    from .. import __version__
    t0 = time.time()
    informe.marcar_interrumpidas()
    try:
        condiciones = _condiciones()
    except Exception:     # noqa: BLE001
        condiciones = {}
    corrida = {"inicio": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t0)),
               "version": __version__, **condiciones}
    motivo, esperado = _esperar_si_ocupada(condiciones)
    if motivo:
        informe.registrar(corrida | {"pospuesta": motivo, "esperado_min": esperado})
        return 1          # se vuelve a intentar en la siguiente fecha programada
    try:
        _correr_etapas(corrida, t0)
    except Exception as e:     # noqa: BLE001 - que quede en el informe y en registro.log
        logging.getLogger("nightkeeper").exception("La limpieza programada falló")
        corrida["errores"] = corrida.get("errores", []) + [f"Error inesperado: {e or type(e).__name__}"]
        corrida["duracion_s"] = round(time.time() - t0, 1)
        informe.registrar(corrida)
        return 1
    return 0


def _correr_etapas(corrida: dict, t0: float) -> None:
    import time
    from . import informe
    informe.registrar(corrida | {"en_curso": True, "etapa": "limpieza"})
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
    try:
        reinicio = reinicio_pendiente()
    except Exception:     # noqa: BLE001
        reinicio = False
    for c in elegidas:
        if c.requiere_admin and not admin:
            saltadas.append([c.nombre, "necesita administrador"])
            continue
        if reinicio and c.clave in REQUIEREN_REINICIO:
            saltadas.append([c.nombre, "Windows tiene un reinicio pendiente: se hace después de reiniciar"])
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
    informe.registrar(corrida | {"en_curso": True, "etapa": "actualizar programas"})
    try:          # actualizar programas, si el usuario lo activo (politicas en actualizador.json)
        from . import actualizador
        corrida["actualizacion"] = actualizador.correr_automatico()
    except Exception as e:     # noqa: BLE001
        errores.append(f"Actualizar programas falló: {e}")
    informe.registrar(corrida | {"en_curso": True, "etapa": "revisar discos"})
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
